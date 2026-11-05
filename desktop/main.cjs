const { app, BrowserWindow, dialog, ipcMain, shell } = require('electron');
const path = require('path');
const isDev = !app.isPackaged;
function createWindow(){
  const win=new BrowserWindow({width:1440,height:940,minWidth:900,minHeight:650,backgroundColor:'#f8f9fc',webPreferences:{preload:path.join(__dirname,'preload.cjs'),contextIsolation:true,nodeIntegration:false}});
  if(isDev) win.loadURL('http://localhost:5173'); else win.loadFile(path.join(__dirname,'../dist/index.html'));
}
app.whenReady().then(()=>{createWindow();app.on('activate',()=>{if(BrowserWindow.getAllWindows().length===0)createWindow()})});
app.on('window-all-closed',()=>{if(process.platform!=='darwin')app.quit()});
ipcMain.handle('sortwise:choose-folder',async()=>{const result=await dialog.showOpenDialog({properties:['openDirectory']});return result.canceled?null:result.filePaths[0]});
ipcMain.handle('sortwise:open-path',async(_,target)=>{return shell.openPath(target)});
