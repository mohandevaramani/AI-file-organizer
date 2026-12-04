const { contextBridge, ipcRenderer } = require('electron');

const apiArg = process.argv.find((arg) => arg.startsWith('--sortwise-api-url='));
const apiBaseUrl = apiArg
  ? apiArg.slice('--sortwise-api-url='.length)
  : 'http://127.0.0.1:8000';

contextBridge.exposeInMainWorld('sortwiseDesktop', {
  apiBaseUrl,
  chooseFolder: () => ipcRenderer.invoke('sortwise:choose-folder'),
  openPath: (target) => ipcRenderer.invoke('sortwise:open-path', target)
});
