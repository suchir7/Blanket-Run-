const API = import.meta.env.VITE_API_URL || 'http://localhost:8000'
export const identities = [{id:'coord-01',label:'Maya Chen · Coordinator',role:'coordinator'},{id:'vol-01',label:'Arjun Rao · Volunteer',role:'volunteer'},{id:'vol-02',label:'Leah Kim · Volunteer',role:'volunteer'},{id:'shelter-01',label:'Harbor House · Shelter',role:'shelter'}]
export async function api<T>(path:string, user:string, init:RequestInit={}):Promise<T>{
 const response=await fetch(`${API}${path}`,{...init,headers:{'Content-Type':'application/json','X-Demo-User':user,...init.headers}})
 const data=await response.json().catch(()=>({error:'The server returned an unreadable response'}))
 if(!response.ok) throw new Error(data.error||`Request failed (${response.status})`)
 return data as T
}
export type Lot={id:string;centre:string;item:string;physical:number;reserved:number;available:number;condition:string;status?:string;verified?:boolean}
export type RequestItem={id:string;shelter:string;item:string;quantity:number;urgency:string;needBy:string;version:number;accepted:number;inTransit:number;reserved:number;allocated:number;conflict?:boolean}
export type Task={id:string;requestId:string;shelter:string;centre:string;item:string;quantity:number;status:string;volunteer?:string}
