const electron = require('electron');
if (typeof electron === 'string') {
  const { spawn } = require('child_process');
  const child = spawn(electron, [__dirname, '--no-sandbox', '--disable-gpu-sandbox'], { stdio: 'inherit' });
  child.on('close', (code) => process.exit(code || 0));
  return;
}

const { app, BrowserWindow, dialog, ipcMain, shell } = electron;
app.commandLine.appendSwitch('no-sandbox');
app.commandLine.appendSwitch('disable-gpu-sandbox');
app.commandLine.appendSwitch('disable-gpu');
app.commandLine.appendSwitch('disable-gpu-process-crash-limit');

const path = require('path');
const http = require('http');
const net = require('net');
const fs = require('fs');
const { spawn, execSync } = require('child_process');

let mainWindow = null;
let backendProcess = null;
let spawnedByUs = false;
let activeApiBaseUrl = 'http://127.0.0.1:8000';
let lastBackendError = '';

const isDev = !app.isPackaged && process.env.VITE_DEV_SERVER === 'true';

function logDesktop(msg) {
  const line = `${new Date().toISOString()} [Desktop] ${msg}\n`;
  try {
    console.log(line.trimEnd());
  } catch {}
  try {
    const dir = app.getPath('userData');
    fs.mkdirSync(dir, { recursive: true });
    fs.appendFileSync(path.join(dir, 'desktop.log'), line, 'utf8');
  } catch {}
}

// Enforce single instance so desktop shortcut focuses the open app
const gotLock = app.requestSingleInstanceLock();
logDesktop(`Startup pid=${process.pid} isPackaged=${app.isPackaged} gotLock=${gotLock} resourcesPath=${process.resourcesPath}`);
if (!gotLock) {
  logDesktop('Single instance lock not acquired; quitting.');
  app.quit();
} else {
  app.on('second-instance', () => {
    if (mainWindow) {
      if (mainWindow.isMinimized()) mainWindow.restore();
      mainWindow.focus();
    }
  });
}

function resolveIconPath() {
  const candidates = [
    path.join(__dirname, 'assets', 'icon.ico'),
    path.join(process.resourcesPath || '', 'assets', 'icon.ico'),
    path.join(__dirname, 'assets', 'icon.png')
  ];
  return candidates.find((p) => p && fs.existsSync(p));
}

function resolveIndexHtmlPath() {
  const packagedPath = path.join(__dirname, 'dist', 'index.html');
  if (fs.existsSync(packagedPath)) {
    return packagedPath;
  }
  return path.join(__dirname, '..', 'dist', 'index.html');
}

function resolvePackagedBackendExe() {
  const exePath = path.join(process.resourcesPath, 'backend', 'sortwise-backend.exe');
  if (fs.existsSync(exePath)) {
    return exePath;
  }
  return null;
}

function getPythonCommand() {
  if (process.env.SORTWISE_PYTHON && fs.existsSync(process.env.SORTWISE_PYTHON)) {
    return process.env.SORTWISE_PYTHON;
  }
  const venvPkgPython = path.resolve(__dirname, '..', 'backend', '.venv-pkg', 'Scripts', 'python.exe');
  if (fs.existsSync(venvPkgPython)) {
    return venvPkgPython;
  }
  const venvPython = path.resolve(__dirname, '..', 'backend', 'venv', 'Scripts', 'python.exe');
  if (fs.existsSync(venvPython)) {
    return venvPython;
  }
  const defaultPython311 = path.join(process.env.LOCALAPPDATA || '', 'Programs', 'Python', 'Python311', 'python.exe');
  if (fs.existsSync(defaultPython311)) {
    return defaultPython311;
  }
  return 'python';
}

function checkPortFree(port) {
  return new Promise((resolve) => {
    const srv = net.createServer();
    srv.once('error', () => resolve(false));
    srv.once('listening', () => {
      srv.close(() => resolve(true));
    });
    srv.listen(port, '127.0.0.1');
  });
}

function getEphemeralPort() {
  return new Promise((resolve, reject) => {
    const srv = net.createServer();
    srv.once('error', reject);
    srv.listen(0, '127.0.0.1', () => {
      const addr = srv.address();
      const port = typeof addr === 'object' && addr ? addr.port : 8000;
      srv.close(() => resolve(port));
    });
  });
}

async function selectBackendPort() {
  if (await checkPortFree(8000)) {
    return 8000;
  }
  return getEphemeralPort();
}

function checkBackendHealthy(baseUrl) {
  return new Promise((resolve) => {
    const req = http.get(`${baseUrl}/api/health`, (res) => {
      res.resume();
      resolve(res.statusCode === 200);
    });
    req.on('error', () => resolve(false));
    req.setTimeout(800, () => {
      req.destroy();
      resolve(false);
    });
  });
}

async function waitForBackendReady(baseUrl, maxAttempts = 120, intervalMs = 250) {
  for (let i = 0; i < maxAttempts; i++) {
    if (spawnedByUs && !backendProcess) {
      return false;
    }
    if (await checkBackendHealthy(baseUrl)) {
      return true;
    }
    await new Promise((r) => setTimeout(r, intervalMs));
  }
  return false;
}

async function startBackend() {
  lastBackendError = '';

  // In development, reuse an already running local backend on 8000 if healthy
  if (!app.isPackaged) {
    const devUrl = 'http://127.0.0.1:8000';
    if (await checkBackendHealthy(devUrl)) {
      activeApiBaseUrl = devUrl;
      console.log('[SortWise Desktop] Reusing active development backend on 127.0.0.1:8000.');
      return true;
    }
  }

  const userDataDir = app.getPath('userData');
  fs.mkdirSync(userDataDir, { recursive: true });

  const port = await selectBackendPort();
  activeApiBaseUrl = `http://127.0.0.1:${port}`;

  const env = {
    ...process.env,
    SORTWISE_HOST: '127.0.0.1',
    SORTWISE_PORT: String(port),
    SORTWISE_DATA_DIR: userDataDir
  };

  if (app.isPackaged) {
    const exePath = resolvePackagedBackendExe();
    logDesktop(`Resolved packaged backend: ${exePath}`);
    if (!exePath) {
      lastBackendError = `Packaged backend executable not found at ${path.join(process.resourcesPath, 'backend', 'sortwise-backend.exe')}.`;
      logDesktop(lastBackendError);
      return false;
    }

    logDesktop(`Starting packaged backend on ${activeApiBaseUrl}...`);
    try {
      backendProcess = spawn(exePath, [], {
        cwd: userDataDir,
        env,
        stdio: 'ignore',
        shell: false,
        windowsHide: true
      });
      logDesktop(`Spawned packaged backend PID=${backendProcess.pid}`);
    } catch (err) {
      lastBackendError = err.message || String(err);
      logDesktop(`Spawn error: ${lastBackendError}`);
      return false;
    }
  } else {
    const rootDir = path.resolve(__dirname, '..');
    const pythonCmd = getPythonCommand();
    console.log(`[SortWise Desktop] Spawning Python backend using "${pythonCmd}" on ${activeApiBaseUrl}...`);
    try {
      backendProcess = spawn(
        pythonCmd,
        ['-m', 'uvicorn', 'backend.app.main:app', '--host', '127.0.0.1', '--port', String(port)],
        {
          cwd: rootDir,
          env,
          stdio: 'inherit',
          shell: false,
          windowsHide: true
        }
      );
    } catch (err) {
      lastBackendError = err.message || String(err);
      return false;
    }
  }

  spawnedByUs = true;

  backendProcess.on('error', (err) => {
    lastBackendError = err.message || String(err);
    console.error('[SortWise Desktop] Failed to spawn backend process:', err);
    backendProcess = null;
  });

  backendProcess.on('exit', (code, signal) => {
    console.log(`[SortWise Desktop] Backend process exited with code ${code} and signal ${signal}`);
    if (code && code !== 0 && !lastBackendError) {
      lastBackendError = `Backend process exited unexpectedly with code ${code}.`;
    }
    backendProcess = null;
  });

  const isReady = await waitForBackendReady(activeApiBaseUrl, 120, 250);
  logDesktop(`waitForBackendReady(${activeApiBaseUrl}) -> ${isReady} lastBackendError=${lastBackendError}`);
  if (!isReady && !lastBackendError) {
    lastBackendError = `Timed out waiting for local backend service on ${activeApiBaseUrl}.`;
  }
  return isReady;
}

function stopBackend() {
  if (spawnedByUs && backendProcess && backendProcess.pid) {
    const pid = backendProcess.pid;
    try {
      console.log(`[SortWise Desktop] Terminating backend process PID ${pid}...`);
      if (process.platform === 'win32') {
        execSync(`taskkill /pid ${pid} /f /t`, { stdio: 'ignore', windowsHide: true });
      } else {
        backendProcess.kill('SIGTERM');
      }
    } catch (e) {
      // Process may have already exited
    } finally {
      backendProcess = null;
      spawnedByUs = false;
    }
  }
}

function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1400,
    height: 900,
    minWidth: 960,
    minHeight: 640,
    title: 'SortWise AI File Organizer',
    icon: resolveIconPath(),
    backgroundColor: '#f4f4f5',
    show: false,
    webPreferences: {
      preload: path.join(__dirname, 'preload.cjs'),
      contextIsolation: true,
      nodeIntegration: false,
      additionalArguments: [`--sortwise-api-url=${activeApiBaseUrl}`]
    }
  });

  mainWindow.removeMenu();

  mainWindow.once('ready-to-show', () => {
    mainWindow?.show();
  });

  if (isDev) {
    mainWindow.loadURL('http://localhost:5173');
  } else {
    mainWindow.loadFile(resolveIndexHtmlPath());
  }

  mainWindow.on('closed', () => {
    mainWindow = null;
  });
}

async function bootApplication() {
  logDesktop('bootApplication() starting...');
  const ready = await startBackend();
  if (!ready) {
    logDesktop(`Backend startup failed: ${lastBackendError}`);
    const logPath = path.join(app.getPath('userData'), 'backend.log');
    const result = await dialog.showMessageBox({
      type: 'error',
      title: 'SortWise Backend Startup Failed',
      message: 'SortWise could not start its local Python backend service.',
      detail: `${lastBackendError || 'Unknown startup error.'}\n\nDiagnostic log: ${logPath}`,
      buttons: ['Retry', 'Quit'],
      defaultId: 0,
      cancelId: 1
    });

    if (result.response === 0) {
      stopBackend();
      await bootApplication();
      return;
    }

    stopBackend();
    app.quit();
    return;
  }

  createWindow();
}

app.whenReady().then(async () => {
  logDesktop(`app.whenReady() fired, gotLock=${gotLock}`);
  if (!gotLock) return;
  await bootApplication();

  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) {
      createWindow();
    }
  });
});

app.on('before-quit', () => {
  stopBackend();
});

app.on('window-all-closed', () => {
  stopBackend();
  if (process.platform !== 'darwin') {
    app.quit();
  }
});

app.on('will-quit', () => {
  stopBackend();
});

// IPC Handler: Native folder picker
ipcMain.handle('sortwise:choose-folder', async () => {
  const result = await dialog.showOpenDialog(mainWindow, {
    properties: ['openDirectory', 'createDirectory']
  });
  return result.canceled ? null : result.filePaths[0];
});

// IPC Handler: Reveal path in Windows Explorer
ipcMain.handle('sortwise:open-path', async (_, target) => {
  if (!target) return 'No path provided';
  return shell.openPath(target);
});
