import { clearCognitoSession, cognitoEnabled, getCognitoIdToken, refreshCognitoSession } from './cognito'

const API = import.meta.env.VITE_API_URL || (cognitoEnabled?'/api':`http://${window.location.hostname}:8000`)

export type Account = {
 id: string
 name: string
 email: string
 role: 'coordinator'|'volunteer'|'shelter'
 status: 'active'|'pending_approval'|'rejected'
}

export class ApiError extends Error {
 constructor(message:string, public readonly status:number) {
  super(message)
  this.name='ApiError'
 }
}

export async function api<T>(path:string, init:RequestInit={}):Promise<T>{
 const send=async(retry:boolean):Promise<Response>=>{
  const headers=new Headers(init.headers)
  if(!headers.has('Content-Type'))headers.set('Content-Type','application/json')
  if(cognitoEnabled){
   const token=getCognitoIdToken()
   if(token)headers.set('Authorization',`Bearer ${token}`)
   else headers.delete('Authorization')
  }
  let response:Response
  try{
   response=await fetch(`${API}${path}`,{...init,headers,credentials:cognitoEnabled?'omit':'include'})
  }catch(error){
   throw new Error(error instanceof Error?`Could not reach the Blanket Run API: ${error.message}`:'Could not reach the Blanket Run API')
  }
  if(cognitoEnabled&&response.status===401&&retry&&await refreshCognitoSession())return send(false)
  return response
 }
 const method=(init.method||'GET').toUpperCase()
 const rateLimitRetries=method==='GET'?2:0
 let response:Response
 for(let attempt=0;;attempt++){
  response=await send(true)
  if(response.status!==429||attempt>=rateLimitRetries)break
  const retryAfter=Number(response.headers.get('Retry-After'))
  const delay=Number.isFinite(retryAfter)&&retryAfter>=0
   ?Math.min(retryAfter*1000,5000)
   :400*2**attempt+Math.floor(Math.random()*250)
  await new Promise(resolve=>setTimeout(resolve,delay))
 }
 let data:{error?:string}
 try{data=await response.json()}catch{
  if(response.ok)throw new Error('The server returned an unreadable response')
  data={error:'The server returned an unreadable error response'}
 }
 if(!response.ok){
  if(cognitoEnabled&&(response.status===401||path==='/auth/me'&&response.status===403))clearCognitoSession()
  if(response.status===401&&!path.startsWith('/auth/'))window.dispatchEvent(new Event('blanket:unauthorized'))
  throw new ApiError(data.error||`Request failed (${response.status})`,response.status)
 }
 return data as T
}

export type Lot={id:string;centre:string;item:string;physical:number;reserved:number;available:number;condition:string;status?:string;verified?:boolean}
export type RequestItem={id:string;shelter:string;item:string;quantity:number;urgency:string;needBy:string;version:number;accepted:number;inTransit:number;reserved:number;allocated:number;conflict?:boolean}
export type Task={id:string;requestId:string;shelter:string;centre:string;item:string;quantity:number;status:string;volunteer?:string}
