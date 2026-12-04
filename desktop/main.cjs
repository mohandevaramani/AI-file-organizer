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
const fs = require('fs');
const { spawn, execSync } = require('child_process');

let mainWindow = null;
let backendProcess = null;
let spawnedByUs = false;

const isDev = !app?.isPackaged && process.env.VITE_DEV_SERVER === 'true';

// Helper to check if backend is listening
function checkBackendHealthy() {
  return new Promise((resolve) => {
    const req = http.get('http://127.0.0.1:8000/api/health', (res) => {
      resolve(res.statusCode === 200);
    });
    req.on('error', () => resolve(false));
    req.setTimeout(800, () => {
      req.destroy();
      resolve(false);
    });
  });
}

// Find suitable Python executable
function getPythonCommand() {
  if (process.env.SORTWISE_PYTHON && fs.existsSync(process.env.SORTWISE_PYTHON)) {
    return process.env.SORTWISE_PYTHON;
  }
  const defaultPython311 = path.join(process.env.LOCALAPPDATA || '', 'Programs', 'Python', 'Python311', 'python.exe');
  if (fs.existsSync(defaultPython311)) {
    return defaultPython311;
  }
  const venvPython = path.resolve(__dirname, '..', 'backend', 'venv', 'Scripts', 'python.exe');
  if (fs.existsSync(venvPython)) {
    return venvPython;
  }
  return 'python';
}

// Poll backend until ready
async function waitForBackendReady(maxAttempts = 30, intervalMs = 500) {
  for (let i = 0; i < maxAttempts; i++) {
    const healthy = await checkBackendHealthy();
    if (healthy) return true;
    await new Promise((r) => setTimeout(r, intervalMs));
  }
  return false;
}

async function startBackend() {
  const alreadyRunning = await checkBackendHealthy();
  if (alreadyRunning) {
    console.log('[SortWise Desktop] Backend service is already active on 127.0.0.1:8000.');
    return true;
  }

  const rootDir = path.resolve(__dirname, '..');
  const pythonCmd = getPythonCommand();
  console.log(`[SortWise Desktop] Spawning Python backend service using "${pythonCmd}"...`);

  try {
    backendProcess = spawn(
      pythonCmd,
      ['-m', 'uvicorn', 'backend.app.main:app', '--host', '127.0.0.1', '--port', '8000'],
      {
        cwd: rootDir,
        stdio: 'inherit',
        shell: true,
        windowsHide: true
      }
    );
    spawnedByUs = true;

    backendProcess.on('error', (err) => {
      console.error('[SortWise Desktop] Failed to spawn backend process:', err);
    });

    backendProcess.on('exit', (code, signal) => {
      console.log(`[SortWise Desktop] Backend process exited with code ${code} and signal ${signal}`);
      backendProcess = null;
      spawnedByUs = false;
    });

    const isReady = await waitForBackendReady(25, 600);
    if (!isReady) {
      console.warn('[SortWise Desktop] Backend did not respond within expected startup window.');
    }
    return isReady;
  } catch (err) {
    console.error('[SortWise Desktop] Error during backend initialization:', err);
    return false;
  }
}

function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1400,
    height: 900,
    minWidth: 960,
    minHeight: 640,
    title: 'SortWise – Offline AI File Organizer',
    backgroundColor: '#f4f4f5',
    webPreferences: {
      preload: path.join(__dirname, 'preload.cjs'),
      contextIsolation: true,
      nodeIntegration: false
    }
  });

  mainWindow.removeMenu();

  if (isDev) {
    mainWindow.loadURL('http://localhost:5173');
  } else {
    const indexPath = path.join(__dirname, '../dist/index.html');
    mainWindow.loadFile(indexPath);
  }

  mainWindow.on('closed', () => {
    mainWindow = null;
  });
}

function stopBackend() {
  if (spawnedByUs && backendProcess && backendProcess.pid) {
    try {
      console.log(`[SortWise Desktop] Terminating child backend process PID ${backendProcess.pid}...`);
      if (process.platform === 'win32') {
        execSync(`taskkill /pid ${backendProcess.pid} /f /t`);
      } else {
        backendProcess.kill('SIGTERM');
      }
    } catch (e) {
      // Process might have already exited
    } finally {
      backendProcess = null;
      spawnedByUs = false;
    }
  }
}

app.whenReady().then(async () => {
  createWindow();
  const ready = await startBackend();
  if (!ready && mainWindow) {
    const isHealthy = await checkBackendHealthy();
    if (!isHealthy) {
      dialog.showMessageBox(mainWindow, {
        type: 'warning',
        title: 'SortWise Backend Notice',
        message: 'The local Python backend is still starting or requires Python 3.10+ installed with dependencies.',
        detail: 'SortWise will operate in offline heuristic mode or you can run "launch-backend.bat" in the application folder.',
        buttons: ['Continue Anyway', 'Retry Connection']
      }).then(async ({ response }) => {
        if (response === 1) {
          await waitForBackendReady(10, 500);
          mainWindow?.webContents?.reload();
        }
      });
    }
  }

  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) {
      createWindow();
    }
  });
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
