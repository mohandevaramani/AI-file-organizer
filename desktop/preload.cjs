const {contextBridge,ipcRenderer}=require('electron');
contextBridge.exposeInMainWorld('sortwiseDesktop',{
  chooseFolder:()=>ipcRenderer.invoke('sortwise:choose-folder'),
  openPath:(target)=>ipcRenderer.invoke('sortwise:open-path',target)
});
