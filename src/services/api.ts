import {initialFiles,sessions,initialRules} from '../mock/files';
import type {FileItem} from '../types';
// Replace these mock implementations with fetch() calls to the FastAPI service.
// Keep the Promise-based signatures so UI components remain backend-agnostic.
const wait=(ms=650)=>new Promise(r=>setTimeout(r,ms));
export const api={
 async getDashboard(){await wait(450);return {files:1248,folders:38,duplicates:24,cleaned:'2.4 GB',categories:(await import('../mock/files')).categoryData,activity:sessions};},
 async getFiles(){await wait();return structuredClone(initialFiles);},
 async getSessions(){await wait(450);return structuredClone(sessions);},
 async getRules(){await wait(350);return structuredClone(initialRules);},
 async search(q:string){await wait(550);return initialFiles.filter(f=>(f.name+' '+f.subject+' '+f.snippet).toLowerCase().includes(q.toLowerCase().split(' ').slice(-1)[0]||'')).slice(0,5);},
 async applyOrganization(files:FileItem[]){await wait(2200);return {organized:files.filter(f=>!f.excluded).length,folders:9};},
 async undo(id?:string){await wait(500);return {success:true,id};},
 async chooseFolder(){await wait(500);return {path:'/Users/you/Downloads',count:142,size:'1.8 GB'};}
};