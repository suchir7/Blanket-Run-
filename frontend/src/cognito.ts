const region = import.meta.env.VITE_COGNITO_REGION as string | undefined
const clientId = import.meta.env.VITE_COGNITO_CLIENT_ID as string | undefined
const userPoolId = import.meta.env.VITE_COGNITO_USER_POOL_ID as string | undefined
const ID_TOKEN_KEY = 'blanket_run_cognito_id_token'
const REFRESH_TOKEN_KEY = 'blanket_run_cognito_refresh_token'

export const cognitoEnabled = Boolean(region && clientId && userPoolId)

class CognitoError extends Error {
 constructor(message:string, public readonly code:string) {
  super(message)
  this.name='CognitoError'
 }
}

async function cognitoRequest<T>(action:string,payload:Record<string,unknown>):Promise<T>{
 if(!region)throw new Error('Cognito region is not configured')
 let response:Response
 try{
  response=await fetch(`https://cognito-idp.${region}.amazonaws.com/`,{
   method:'POST',
   headers:{
    'Content-Type':'application/x-amz-json-1.1',
    'X-Amz-Target':`AWSCognitoIdentityProviderService.${action}`
   },
   body:JSON.stringify(payload)
  })
 }catch(error){
  throw new Error(error instanceof Error?`Could not reach Amazon Cognito: ${error.message}`:'Could not reach Amazon Cognito')
 }
 let data:{message?:string;Message?:string;__type?:string}
 try{data=await response.json()}catch{
  if(response.ok)throw new Error('Amazon Cognito returned an unreadable response')
  throw new Error('Amazon Cognito returned an unreadable error response')
 }
 if(!response.ok){
  const code=((data.__type||'').split('#').pop()||'CognitoError').split(':')[0]
  throw new CognitoError(data.message||data.Message||`Cognito request failed (${response.status})`,code)
 }
 return data as T
}

type AuthenticationResult={IdToken?:string;RefreshToken?:string}

async function authenticate(email:string,password:string){
 const result=await cognitoRequest<{AuthenticationResult?:AuthenticationResult}>('InitiateAuth',{
  AuthFlow:'USER_PASSWORD_AUTH',
  ClientId:clientId,
  AuthParameters:{USERNAME:email.trim().toLowerCase(),PASSWORD:password}
 })
 const tokens=result.AuthenticationResult
 if(!tokens?.IdToken)throw new Error('Amazon Cognito did not return an ID token')
 sessionStorage.setItem(ID_TOKEN_KEY,tokens.IdToken)
 if(tokens.RefreshToken)sessionStorage.setItem(REFRESH_TOKEN_KEY,tokens.RefreshToken)
}

export async function signUpCognito(name:string,email:string,password:string){
 const response=await cognitoRequest<{UserConfirmed?:boolean}>('SignUp',{
  ClientId:clientId,
  Username:email.trim().toLowerCase(),
  Password:password,
  UserAttributes:[
   {Name:'name',Value:name.trim()},
   {Name:'email',Value:email.trim().toLowerCase()}
  ]
 })
 if(!response.UserConfirmed)throw new Error('Staging sign-up did not auto-confirm. No confirmation email is sent; contact the deployment administrator.')
 await authenticate(email,password)
}

export async function signInCognito(email:string,password:string){
 await authenticate(email,password)
}

export function getCognitoIdToken(){
 return sessionStorage.getItem(ID_TOKEN_KEY)
}

export async function refreshCognitoSession(){
 const refreshToken=sessionStorage.getItem(REFRESH_TOKEN_KEY)
 if(!refreshToken||!clientId)return false
 try{
  const result=await cognitoRequest<{AuthenticationResult?:AuthenticationResult}>('InitiateAuth',{
   AuthFlow:'REFRESH_TOKEN_AUTH',
   ClientId:clientId,
   AuthParameters:{REFRESH_TOKEN:refreshToken}
  })
  const idToken=result.AuthenticationResult?.IdToken
  if(!idToken)throw new Error('Amazon Cognito did not return a refreshed ID token')
  sessionStorage.setItem(ID_TOKEN_KEY,idToken)
  if(result.AuthenticationResult?.RefreshToken){
   sessionStorage.setItem(REFRESH_TOKEN_KEY,result.AuthenticationResult.RefreshToken)
  }
  return true
 }catch(error){
  if(error instanceof CognitoError&&['NotAuthorizedException','UserNotFoundException'].includes(error.code)){
   clearCognitoSession()
   return false
  }
  throw error
 }
}

export function clearCognitoSession(){
 sessionStorage.removeItem(ID_TOKEN_KEY)
 sessionStorage.removeItem(REFRESH_TOKEN_KEY)
}
