// Optional FastAPI transport. Set VITE_USE_API=true and VITE_API_BASE_URL in .env.local.
// The mock API remains the default so the demo works without Python.
const BASE=import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000';
async function request<T>(path:string,init?:RequestInit):Promise<T>{
  const response=await fetch(`${BASE}${path}`,{...init,headers:{'Content-Type':'application/json',...(init?.headers||{})}});
  if(!response.ok){const body=await response.json().catch(()=>({detail:response.statusText}));throw new Error(body.detail||'API request failed');}
  return response.json() as Promise<T>;
}
export const httpApi={
  health:()=>request<{ok:boolean;allowed_root:string}>('/api/health'),
  listFiles:(source:string)=>request<any>(`/api/files?source=${encodeURIComponent(source)}`),
  preview:(payload:any)=>request<any>('/api/organize/preview',{method:'POST',body:JSON.stringify(payload)}),
  apply:(preview_id:string)=>request<any>('/api/organize/apply',{method:'POST',body:JSON.stringify({preview_id,confirm:true})}),
  history:()=>request<any[]>('/api/history'),
  undo:(session_id:string)=>request<any>('/api/history/undo',{method:'POST',body:JSON.stringify({session_id})}),
  search:(q:string,source:string)=>request<any>(`/api/search?q=${encodeURIComponent(q)}&source=${encodeURIComponent(source)}`),
  rules:()=>request<any[]>('/api/rules'),
  saveRules:(rules:any[])=>request<any>('/api/rules',{method:'PUT',body:JSON.stringify(rules)})
};
