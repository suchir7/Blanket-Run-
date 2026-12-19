"""Local development API for Blanket Run. Replace repository adapter with DynamoDB for AWS."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, urlsplit
from http.cookies import SimpleCookie, CookieError
import hashlib, hmac, json, os, re, secrets, sys, threading, time, uuid
from datetime import datetime, timedelta, timezone
from getpass import getpass

ROOT = Path(__file__).parent
DATA = ROOT / "data.json"
LOCK = threading.RLock()
_DYNAMODB_TABLE = None
SESSION_COOKIE = "blanket_session"
SESSION_TTL = 12 * 60 * 60
PASSWORD_ITERATIONS = 600_000
PASSWORD_MIN_LENGTH = 12
PASSWORD_MAX_LENGTH = 128
AUTH_FAILURES = {}
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
SEED = {
 "users": [],
 "sessions": [],
 "lots": [
  {"id":"lot-01","centre":"Northside Collection Hub","item":"blankets","physical":84,"reserved":20,"condition":"Excellent","verified":True},
  {"id":"lot-02","centre":"Northside Collection Hub","item":"jackets","physical":42,"reserved":10,"condition":"Good","verified":True},
  {"id":"lot-03","centre":"Riverside Community Hall","item":"blankets","physical":56,"reserved":0,"condition":"Good","verified":True},
  {"id":"lot-04","centre":"Riverside Community Hall","item":"jackets","physical":28,"reserved":0,"condition":"Excellent","verified":True}],
 "requests": [
  {"id":"req-01","shelter":"Harbor House","item":"blankets","quantity":40,"urgency":"Urgent","needBy":"2026-12-18","version":1,"accepted":0,"inTransit":0,"reserved":20,"allocated":20},
  {"id":"req-02","shelter":"St. Anne's Family Shelter","item":"jackets","quantity":24,"urgency":"High","needBy":"2026-12-19","version":1,"accepted":0,"inTransit":0,"reserved":0,"allocated":0},
  {"id":"req-03","shelter":"Sunrise Warming Center","item":"blankets","quantity":60,"urgency":"Normal","needBy":"2026-12-22","version":1,"accepted":0,"inTransit":0,"reserved":0,"allocated":0}],
 "tasks": [{"id":"task-01","requestId":"req-01","shelter":"Harbor House","centre":"Northside Collection Hub","item":"blankets","quantity":20,"status":"AVAILABLE","volunteer":None,"version":1}], "events": []}

def now(): return datetime.now(timezone.utc).isoformat()
def dynamodb_table():
 global _DYNAMODB_TABLE
 table_name=os.environ.get("DYNAMODB_TABLE")
 if not table_name: return None
 if _DYNAMODB_TABLE is None:
  import boto3
  _DYNAMODB_TABLE=boto3.resource("dynamodb").Table(table_name)
 return _DYNAMODB_TABLE

class DynamoWriteLock:
 def __enter__(self):
  self.table=dynamodb_table()
  if self.table is None: return self
  self.owner=uuid.uuid4().hex
  deadline=time.monotonic()+8
  while True:
   try:
    self.table.put_item(
     Item={"pk":"APP#LOCK","sk":"WRITE","owner":self.owner,"expiresAt":int(time.time())+30},
     ConditionExpression="attribute_not_exists(pk) OR expiresAt < :now",
     ExpressionAttributeValues={":now":int(time.time())})
    return self
   except Exception as error:
    code=getattr(error,"response",{}).get("Error",{}).get("Code")
    if code!="ConditionalCheckFailedException": raise RuntimeError(f"Unable to acquire the DynamoDB state lock: {error}") from error
    if time.monotonic()>=deadline: raise TimeoutError("DynamoDB state is busy; retry the request")
    time.sleep(0.05)

 def __exit__(self,exc_type,exc_value,traceback):
  if self.table is not None:
   try:
    self.table.delete_item(
     Key={"pk":"APP#LOCK","sk":"WRITE"},
     ConditionExpression="owner = :owner",
     ExpressionAttributeValues={":owner":self.owner})
   except Exception as error:
    code=getattr(error,"response",{}).get("Error",{}).get("Code")
    if code!="ConditionalCheckFailedException":
     raise RuntimeError(f"Unable to release the DynamoDB state lock: {error}") from error

STATE_WRITE_LOCK=DynamoWriteLock()

def load():
 table=dynamodb_table()
 if table is not None:
  response=table.get_item(Key={"pk":"APP#STATE","sk":"STATE"},ConsistentRead=True)
  item=response.get("Item")
  if item is None: return json.loads(json.dumps(SEED))
  try: db=json.loads(item["payload"])
  except (KeyError,ValueError,TypeError) as error: raise RuntimeError(f"Unable to read DynamoDB application state: {error}") from error
  if not isinstance(db,dict): raise RuntimeError("DynamoDB application state must contain a JSON object")
  db.setdefault("users",[])
  db.setdefault("sessions",[])
  if not isinstance(db["users"],list) or not isinstance(db["sessions"],list):
   raise RuntimeError("DynamoDB application state users and sessions must be arrays")
  return db
 if not DATA.exists(): return json.loads(json.dumps(SEED))
 try: db=json.loads(DATA.read_text(encoding="utf-8"))
 except (ValueError,OSError) as error: raise RuntimeError(f"Unable to read local database: {error}") from error
 if not isinstance(db,dict): raise RuntimeError("Local database must contain a JSON object")
 db.setdefault("users",[])
 db.setdefault("sessions",[])
 if not isinstance(db["users"],list) or not isinstance(db["sessions"],list):
  raise RuntimeError("Local database users and sessions must be arrays")
 return db
def save(db):
 table=dynamodb_table()
 if table is not None:
  payload=json.dumps(db,separators=(",",":"))
  if len(payload.encode("utf-8"))>350*1024:
   raise RuntimeError("Staging state is too large for the single-item DynamoDB store")
  table.put_item(Item={"pk":"APP#STATE","sk":"STATE","payload":payload})
  return
 temporary=DATA.with_suffix(".json.tmp")
 temporary.write_text(json.dumps(db,indent=2),encoding="utf-8")
 os.replace(temporary,DATA)
def normalized_email(value):
 return str(value or "").strip().lower()
def valid_email(value):
 return len(value)<=254 and EMAIL_PATTERN.fullmatch(value) is not None
def password_digest(password,salt,iterations=PASSWORD_ITERATIONS):
 return hashlib.pbkdf2_hmac("sha256",password.encode("utf-8"),salt,iterations).hex()
def set_password(user,password):
 salt=secrets.token_bytes(16)
 user["passwordSalt"]=salt.hex()
 user["passwordIterations"]=PASSWORD_ITERATIONS
 user["passwordHash"]=password_digest(password,salt)
def verify_password(user,password):
 try:
  expected=user["passwordHash"]
  salt=bytes.fromhex(user["passwordSalt"])
  iterations=int(user["passwordIterations"])
 except (KeyError,ValueError,TypeError):
  return False
 actual=password_digest(password,salt,iterations)
 return hmac.compare_digest(actual,expected)
def public_user(user):
 return {key:user[key] for key in ("id","name","email","role","status") if key in user}
def create_session(db,user):
 token=secrets.token_urlsafe(32)
 expires=datetime.now(timezone.utc)+timedelta(seconds=SESSION_TTL)
 db["sessions"].append({"tokenHash":hashlib.sha256(token.encode()).hexdigest(),"userId":user["id"],"expiresAt":expires.isoformat()})
 return token
def valid_origin(origin):
 if not origin: return True
 allowed={value.strip() for value in os.environ.get("BLANKET_ALLOWED_ORIGINS","").split(",") if value.strip()}
 if origin in allowed: return True
 if os.environ.get("AWS_LAMBDA_FUNCTION_NAME"):
  parsed=urlsplit(origin)
  return parsed.scheme=="https" and bool(parsed.hostname) and parsed.hostname.endswith(".cloudfront.net")
 parsed=urlsplit(origin)
 return parsed.scheme=="http" and parsed.hostname in ("localhost","127.0.0.1")
def create_admin():
 db=load()
 if any(user.get("role")=="coordinator" and user.get("status")=="active" and user.get("passwordHash") and user.get("passwordSalt") and user.get("passwordIterations") for user in db["users"]):
  raise SystemExit("A coordinator account already exists; refusing to create another bootstrap account.")
 name=input("Coordinator name: ").strip()
 email=normalized_email(input("Coordinator email: "))
 password=getpass("Coordinator password (12-128 characters): ")
 confirmation=getpass("Confirm password: ")
 if not name or len(name)>100: raise SystemExit("Enter a name of at most 100 characters.")
 if not valid_email(email): raise SystemExit("Enter a valid email address.")
 if len(password)<PASSWORD_MIN_LENGTH or len(password)>PASSWORD_MAX_LENGTH: raise SystemExit(f"Password must be between {PASSWORD_MIN_LENGTH} and {PASSWORD_MAX_LENGTH} characters.")
 if password!=confirmation: raise SystemExit("Passwords do not match.")
 if any(normalized_email(user.get("email"))==email for user in db["users"]): raise SystemExit("An account with this email already exists.")
 user={"id":"user-"+uuid.uuid4().hex,"name":name,"email":email,"role":"coordinator","status":"active","createdAt":now()}
 set_password(user,password); db["users"].append(user); save(db)
 print(f"Coordinator account created for {email}. Sign in through the app.")
class API(BaseHTTPRequestHandler):
 def log_message(self, fmt,*args): print("%s %s"%(self.log_date_time_string(),fmt%args))
 def send(self,status,obj=None,headers=None):
  raw=b"" if obj is None else json.dumps(obj).encode()
  self.send_response(status)
  self.send_header("Content-Type","application/json")
  self.send_header("Cache-Control","no-store")
  origin=self.headers.get("Origin")
  if origin and valid_origin(origin):
   self.send_header("Access-Control-Allow-Origin",origin)
   self.send_header("Access-Control-Allow-Credentials","true")
   self.send_header("Vary","Origin")
  elif not origin: self.send_header("Access-Control-Allow-Origin","*")
  self.send_header("Access-Control-Allow-Headers","Content-Type,Authorization")
  self.send_header("Access-Control-Allow-Methods","GET,POST,PATCH,OPTIONS")
  for name,value in headers or []: self.send_header(name,value)
  self.end_headers()
  if raw: self.wfile.write(raw)
 def body(self):
  try: return json.loads(self.rfile.read(int(self.headers.get("Content-Length",0))) or b"{}")
  except (ValueError,TypeError): raise ValueError("Request body must be valid JSON")
 def actor(self,db):
  try:
   cookie=SimpleCookie(self.headers.get("Cookie",""))
  except CookieError:
   return None
  session_cookie=cookie.get(SESSION_COOKIE)
  if not session_cookie: return None
  token_hash=hashlib.sha256(session_cookie.value.encode()).hexdigest()
  session=next((item for item in db.get("sessions",[]) if hmac.compare_digest(item.get("tokenHash",""),token_hash)),None)
  if not session: return None
  try: expires=datetime.fromisoformat(session["expiresAt"])
  except (KeyError,ValueError,TypeError): return None
  if expires<=datetime.now(timezone.utc): return None
  user=next((item for item in db["users"] if item["id"]==session.get("userId")),None)
  return user if user and user.get("status")=="active" else None
 def session_cookie(self,token,max_age=SESSION_TTL):
  secure="; Secure" if os.environ.get("BLANKET_COOKIE_SECURE","").lower()=="true" else ""
  return f"{SESSION_COOKIE}={token}; HttpOnly; SameSite=Lax; Path=/; Max-Age={max_age}{secure}"
 def session_token(self):
  try: cookie=SimpleCookie(self.headers.get("Cookie",""))
  except CookieError: return None
  item=cookie.get(SESSION_COOKIE)
  return item.value if item else None
 def signup(self,db,data):
  account_type=data.get("accountType")
  name=str(data.get("name","")).strip()
  email=normalized_email(data.get("email"))
  password=data.get("password")
  if account_type not in ("volunteer","shelter"): return self.send(422,{"error":"Choose volunteer or shelter account type"})
  if not name or len(name)>100: return self.send(422,{"error":"Enter a name of at most 100 characters"})
  if not valid_email(email): return self.send(422,{"error":"Enter a valid email address"})
  if not isinstance(password,str) or len(password)<PASSWORD_MIN_LENGTH or len(password)>PASSWORD_MAX_LENGTH:
   return self.send(422,{"error":f"Password must be between {PASSWORD_MIN_LENGTH} and {PASSWORD_MAX_LENGTH} characters"})
  if any(normalized_email(user.get("email"))==email for user in db["users"]): return self.send(409,{"error":"An account with this email already exists"})
  user={"id":"user-"+uuid.uuid4().hex,"name":name,"email":email,"role":account_type,"status":"active" if account_type=="volunteer" else "pending_approval","createdAt":now()}
  set_password(user,password)
  db["users"].append(user)
  if account_type=="volunteer":
   token=create_session(db,user)
   self.event(db,"VOLUNTEER_ACCOUNT_CREATED",user["id"])
   save(db)
   return self.send(201,{"user":public_user(user)},[("Set-Cookie",self.session_cookie(token))])
  self.event(db,"SHELTER_ACCESS_REQUESTED",user["id"],meta={"email":email})
  save(db)
  return self.send(202,{"user":public_user(user),"message":"Shelter access is pending coordinator approval"})
 def signin(self,db,data):
  email=normalized_email(data.get("email"))
  password=data.get("password")
  key=self.client_address[0]
  timestamp=time.time()
  failure=AUTH_FAILURES.get(key)
  if failure and timestamp-failure["startedAt"]>900:
   AUTH_FAILURES.pop(key,None); failure=None
  if failure and failure["count"]>=5: return self.send(429,{"error":"Too many sign-in attempts. Try again in 15 minutes."})
  user=next((item for item in db["users"] if normalized_email(item.get("email"))==email),None)
  if isinstance(password,str) and len(password)<=PASSWORD_MAX_LENGTH:
   password_valid=verify_password(user,password) if user and user.get("passwordHash") else False
   if not user or not user.get("passwordHash"): password_digest(password,bytes(16))
  else: password_valid=False
  if not password_valid:
   if failure is None: failure={"count":0,"startedAt":timestamp}
   failure["count"]+=1; AUTH_FAILURES[key]=failure
   return self.send(401,{"error":"Email or password is incorrect"})
  if user.get("status")=="pending_approval": return self.send(403,{"error":"Shelter access is awaiting coordinator approval"})
  if user.get("status")!="active": return self.send(403,{"error":"This account is not active"})
  AUTH_FAILURES.pop(key,None)
  token=create_session(db,user); save(db)
  return self.send(200,{"user":public_user(user)},[("Set-Cookie",self.session_cookie(token))])
 def logout(self,db):
  token=self.session_token()
  if token:
   token_hash=hashlib.sha256(token.encode()).hexdigest()
   db["sessions"]=[session for session in db.get("sessions",[]) if not hmac.compare_digest(session.get("tokenHash",""),token_hash)]
   save(db)
  return self.send(200,{"ok":True},[("Set-Cookie",self.session_cookie("",0))])
 def event(self,db,typ,eid,qty=0,meta=None): db["events"].insert(0,{"id":str(uuid.uuid4()),"type":typ,"entityId":eid,"quantity":qty,"at":now(),"metadata":meta or {}})
 def task_lot(self,db,task):
  if task.get("lotId"): return next((l for l in db["lots"] if l["id"]==task["lotId"]),None)
  return next((l for l in db["lots"] if l["centre"]==task["centre"] and l["item"]==task["item"] and l["reserved"]>=task["quantity"]),None)
 def do_OPTIONS(self):
  if not valid_origin(self.headers.get("Origin")): return self.send(403,{"error":"Origin is not allowed"})
  return self.send(204)
 def do_GET(self):
  if not valid_origin(self.headers.get("Origin")): return self.send(403,{"error":"Origin is not allowed"})
  with LOCK:
   db=load(); path=urlparse(self.path).path
   if path=="/health": return self.send(200,{"ok":True,"mode":"local-development"})
   if path=="/auth/me":
    actor=self.actor(db)
    if not actor: return self.send(401,{"error":"Authentication required"})
    return self.send(200,{"user":public_user(actor)})
   a=self.actor(db)
   if not a: return self.send(401,{"error":"Authentication required"})
   if path=="/admin/access-requests":
    if a["role"]!="coordinator": return self.send(403,{"error":"Coordinator access required"})
    return self.send(200,[public_user(user) for user in db["users"] if user.get("role")=="shelter" and user.get("status")=="pending_approval"])
   if path=="/inventory":
    if a["role"]!="coordinator": return self.send(403,{"error":"Coordinator access required"})
    return self.send(200,[{**x,"available":x["physical"]-x["reserved"]} for x in db["lots"] if x["verified"]])
   if path=="/inventory/pending":
    if a["role"]!="coordinator": return self.send(403,{"error":"Coordinator access required"})
    return self.send(200,[{**x,"available":0} for x in db["lots"] if not x.get("verified")])
   if path=="/requests":
    if a["role"]=="shelter": return self.send(200,[r for r in db["requests"] if r["shelter"]==a["name"]])
    if a["role"]=="coordinator": return self.send(200,db["requests"])
    return self.send(403,{"error":"Coordinator or shelter access required"})
   if path=="/pickups/available":
    if a["role"]!="volunteer": return self.send(403,{"error":"Volunteer access required"})
    return self.send(200,[t for t in db["tasks"] if t["status"]=="AVAILABLE"])
   if path=="/pickups/board":
    if a["role"]!="coordinator": return self.send(403,{"error":"Coordinator access required"})
    return self.send(200,[t for t in db["tasks"] if t["status"] not in ("CANCELLED","CONFIRMED","RETURNED")])
   if path=="/pickups/mine":
    if a["role"]!="volunteer": return self.send(403,{"error":"Volunteer access required"})
    return self.send(200,[t for t in db["tasks"] if t.get("volunteer")==a["id"]])
   if path=="/events":
    if a["role"]!="coordinator": return self.send(403,{"error":"Coordinator access required"})
    return self.send(200,db["events"][:50])
   if path=="/deliveries/pending":
    if a["role"]!="shelter": return self.send(403,{"error":"Shelter access required"})
    return self.send(200,[t for t in db["tasks"] if t["status"]=="DELIVERED" and any(r["id"]==t["requestId"] and r["shelter"]==a["name"] for r in db["requests"])])
   if path=="/dashboard/summary":
    if a["role"]!="coordinator": return self.send(403,{"error":"Coordinator access required"})
    lots=[x for x in db["lots"] if x["verified"]]; tasks=db["tasks"]
    return self.send(200,{"blankets":sum(x["physical"] for x in lots if x["item"]=="blankets"),"jackets":sum(x["physical"] for x in lots if x["item"]=="jackets"),"available":sum(x["physical"]-x["reserved"] for x in lots),"reserved":sum(x["reserved"] for x in lots),"urgent":sum(1 for r in db["requests"] if r["urgency"] in ("Urgent","High") and r["quantity"]>r["accepted"]+r["inTransit"]),"activeRequests":len(db["requests"]),"availableTasks":sum(t["status"]=="AVAILABLE" for t in tasks),"claimedTasks":sum(t["status"]=="CLAIMED" for t in tasks),"inTransit":sum(t["status"]=="IN_TRANSIT" for t in tasks),"conflicts":sum(1 for r in db["requests"] if r.get("conflict"))})
   if path=="/ledger/verify":
    if a["role"]!="coordinator": return self.send(403,{"error":"Coordinator access required"})
    rows=[{"lotId":x["id"],"balanced":x["available"]==x["physical"]-x["reserved"],"available":x["available"],"expected":x["physical"]-x["reserved"]} for x in ({**l,"available":l["physical"]-l["reserved"]} for l in db["lots"])]
    return self.send(200,{"balanced":all(x["balanced"] for x in rows),"lots":rows,"checkedAt":now()})
   if path.startswith("/requests/") and path.endswith("/matches"):
    if a["role"]!="coordinator": return self.send(403,{"error":"Coordinator access required"})
    rid=path.split("/")[2]; req=next((r for r in db["requests"] if r["id"]==rid),None)
    if not req: return self.send(404,{"error":"Request not found"})
    distances={"Northside Collection Hub":2.4,"Riverside Community Hall":5.8}
    matches=[]
    for lot in db["lots"]:
     if lot["verified"] and lot["item"]==req["item"]:
      available=lot["physical"]-lot["reserved"]
      if available>0:
       matches.append({"lotId":lot["id"],"centre":lot["centre"],"item":lot["item"],"available":available,"distanceKm":distances.get(lot["centre"],8.0)})
    matches.sort(key=lambda m:(m["distanceKm"],-m["available"]))
    return self.send(200,{"requestId":rid,"matches":matches})
   return self.send(404,{"error":"Endpoint not found"})
 def do_POST(self):
  if not valid_origin(self.headers.get("Origin")): return self.send(403,{"error":"Origin is not allowed"})
  with LOCK, STATE_WRITE_LOCK:
   try: data=self.body()
   except ValueError as e: return self.send(400,{"error":str(e)})
   db=load(); actor=self.actor(db); path=urlparse(self.path).path
   if path=="/auth/signup":
    if not isinstance(data,dict): return self.send(400,{"error":"Request body must be an object"})
    return self.signup(db,data)
   if path=="/auth/signin":
    if not isinstance(data,dict): return self.send(400,{"error":"Request body must be an object"})
    return self.signin(db,data)
   if path=="/auth/logout": return self.logout(db)
   if path.startswith("/admin/users/") and path.endswith("/approve"):
    if not actor: return self.send(401,{"error":"Authentication required"})
    if actor["role"]!="coordinator": return self.send(403,{"error":"Coordinator access required"})
    uid=path.split("/")[3]; user=next((item for item in db["users"] if item["id"]==uid),None)
    if not user: return self.send(404,{"error":"Account not found"})
    if user.get("role")!="shelter" or user.get("status")!="pending_approval": return self.send(409,{"error":"Only pending shelter accounts can be approved"})
    user["status"]="active"; user["approvedAt"]=now(); user["approvedBy"]=actor["id"]
    self.event(db,"SHELTER_ACCOUNT_APPROVED",uid,meta={"approvedBy":actor["id"]}); save(db)
    return self.send(200,{"user":public_user(user)})
   if path.startswith("/admin/users/") and path.endswith("/reject"):
    if not actor: return self.send(401,{"error":"Authentication required"})
    if actor["role"]!="coordinator": return self.send(403,{"error":"Coordinator access required"})
    uid=path.split("/")[3]; user=next((item for item in db["users"] if item["id"]==uid),None)
    if not user: return self.send(404,{"error":"Account not found"})
    if user.get("role")!="shelter" or user.get("status")!="pending_approval": return self.send(409,{"error":"Only pending shelter accounts can be rejected"})
    user["status"]="rejected"; user["rejectedAt"]=now(); user["rejectedBy"]=actor["id"]
    self.event(db,"SHELTER_ACCOUNT_REJECTED",uid,meta={"rejectedBy":actor["id"]}); save(db)
    return self.send(200,{"user":public_user(user)})
   if not actor: return self.send(401,{"error":"Authentication required"})
   if path=="/requests":
    if actor["role"] not in ("shelter","coordinator"): return self.send(403,{"error":"Shelter or coordinator access required"})
    try: qty=int(data.get("quantity",0)); item=data.get("item"); shelter=data.get("shelter",actor["name"] if actor["role"]=="shelter" else "")
    except (ValueError,TypeError): return self.send(400,{"error":"Quantity must be a whole number"})
    if actor["role"]=="shelter": shelter=actor["name"]
    if qty<1 or item not in ("blankets","jackets") or not shelter: return self.send(422,{"error":"Shelter, item and positive quantity are required"})
    r={"id":"req-"+uuid.uuid4().hex[:8],"shelter":shelter,"item":item,"quantity":qty,"urgency":data.get("urgency","Normal"),"needBy":data.get("needBy",""),"version":1,"accepted":0,"inTransit":0,"reserved":0,"allocated":0}; db["requests"].append(r); self.event(db,"REQUEST_CREATED",r["id"],qty); save(db); return self.send(201,r)
   if path=="/ai/parse-request":
    text=str(data.get("text","")).strip()
    if not text: return self.send(422,{"error":"Request text is required"})
    import re
    quantities=[int(value) for value in re.findall(r"\b(\d+)\b",text)]
    items=[]
    blankets=re.search(r"\b(blankets?|duvet)\b",text,re.I)
    jackets=re.search(r"\b(jackets?|coats?)\b",text,re.I)
    if blankets: items.append({"itemType":"BLANKET","quantity":quantities[0] if quantities else None})
    if jackets:
     jacket_qty=quantities[1] if len(quantities)>1 else (quantities[0] if not blankets and quantities else None)
     items.append({"itemType":"JACKET","quantity":jacket_qty})
    urgency="URGENT" if re.search(r"\burgent|critical|tonight|tomorrow\b",text,re.I) else "NORMAL"
    return self.send(200,{"items":items,"deadlineText":None,"prioritySuggestion":urgency,"needsConfirmation":True,"sourceText":text,"mode":"deterministic-fallback"})
   if path=="/donations":
    if actor["role"]!="coordinator": return self.send(403,{"error":"Coordinator access required"})
    try: qty=int(data.get("quantity",0))
    except (ValueError,TypeError): return self.send(400,{"error":"Quantity must be a whole number"})
    if qty<1 or data.get("item") not in ("blankets","jackets"): return self.send(422,{"error":"Choose a supported item and a positive quantity"})
    lot={"id":"lot-"+uuid.uuid4().hex[:8],"centre":data.get("centre","Northside Collection Hub"),"item":data["item"],"physical":qty,"reserved":0,"condition":data.get("condition","Good"),"verified":False,"status":"PENDING_VERIFICATION"}; db["lots"].append(lot); self.event(db,"DONATION_REGISTERED",lot["id"],qty); save(db); return self.send(201,lot)
   if path=="/donations/verify":
    if actor["role"]!="coordinator": return self.send(403,{"error":"Coordinator access required"})
    try: qty=int(data.get("quantity",0))
    except (ValueError,TypeError): return self.send(400,{"error":"Quantity must be a whole number"})
    if qty<1 or data.get("item") not in ("blankets","jackets"): return self.send(422,{"error":"Choose a supported item and a positive verified quantity"})
    lot={"id":"lot-"+uuid.uuid4().hex[:8],"centre":data.get("centre","Northside Collection Hub"),"item":data["item"],"physical":qty,"reserved":0,"condition":data.get("condition","Good"),"verified":True}; db["lots"].append(lot); self.event(db,"DONATION_VERIFIED",lot["id"],qty); save(db); return self.send(201,lot)
   if path=="/donations/register":
    if actor["role"]!="coordinator": return self.send(403,{"error":"Coordinator access required"})
    try: qty=int(data.get("quantity",0))
    except (ValueError,TypeError): return self.send(400,{"error":"Quantity must be a whole number"})
    if qty<1 or data.get("item") not in ("blankets","jackets"): return self.send(422,{"error":"Choose a supported item and a positive quantity"})
    lot={"id":"lot-"+uuid.uuid4().hex[:8],"centre":data.get("centre","Northside Collection Hub"),"item":data["item"],"physical":qty,"reserved":0,"condition":data.get("condition","Good"),"verified":False,"status":"PENDING_VERIFICATION"}; db["lots"].append(lot); self.event(db,"DONATION_REGISTERED",lot["id"],qty); save(db); return self.send(201,lot)
   if path.startswith("/donations/") and path.endswith("/verify"):
    if actor["role"]!="coordinator": return self.send(403,{"error":"Coordinator access required"})
    lid=path.split("/")[2]; lot=next((l for l in db["lots"] if l["id"]==lid),None)
    if not lot: return self.send(404,{"error":"Donation lot not found"})
    if lot.get("verified"): return self.send(200,lot)
    try: verified_qty=int(data.get("quantity",lot["physical"]))
    except (ValueError,TypeError): return self.send(400,{"error":"Quantity must be a whole number"})
    if verified_qty<1: return self.send(422,{"error":"Verified quantity must be positive"})
    lot["physical"]=verified_qty; lot["verified"]=True; lot["status"]="VERIFIED"; lot["verifiedAt"]=now(); lot["verifiedBy"]=actor["id"]
    self.event(db,"DONATION_VERIFIED",lot["id"],verified_qty); save(db); return self.send(200,lot)
   if path.startswith("/requests/") and path.endswith("/allocate"):
    if actor["role"]!="coordinator": return self.send(403,{"error":"Coordinator access required"})
    rid=path.split("/")[2]; req=next((r for r in db["requests"] if r["id"]==rid),None)
    if not req: return self.send(404,{"error":"Request not found"})
    lot=next((l for l in db["lots"] if l["id"]==data.get("lotId") and l["verified"]),None)
    try: qty=int(data.get("quantity",0))
    except (ValueError,TypeError): return self.send(400,{"error":"Quantity must be a whole number"})
    if not lot or qty<1 or lot["item"]!=req["item"]: return self.send(422,{"error":"Choose a verified lot of the requested item and a positive quantity"})
    if lot["physical"]-lot["reserved"]<qty: return self.send(409,{"error":"Not enough available stock at this collection point"})
    if req["quantity"]-req["accepted"]-req["inTransit"]-req["reserved"]<qty: return self.send(409,{"error":"Allocation exceeds the shelter's remaining need"})
    lot["reserved"]+=qty; req["reserved"]+=qty; req["allocated"]+=qty; task={"id":"task-"+uuid.uuid4().hex[:8],"requestId":rid,"lotId":lot["id"],"shelter":req["shelter"],"centre":lot["centre"],"item":req["item"],"quantity":qty,"status":"AVAILABLE","volunteer":None,"version":1}; db["tasks"].append(task); self.event(db,"STOCK_RESERVED",lot["id"],qty,{"requestId":rid,"taskId":task["id"]}); save(db); return self.send(201,task)
   if path.startswith("/requests/") and path.endswith("/resolve"):
    if actor["role"]!="coordinator": return self.send(403,{"error":"Coordinator access required"})
    rid=path.split("/")[2]; req=next((r for r in db["requests"] if r["id"]==rid),None)
    if not req: return self.send(404,{"error":"Request not found"})
    option=data.get("option")
    if option!="complete": return self.send(422,{"error":"Supported resolution option: complete"})
    committed=req.get("accepted",0)+req.get("inTransit",0)
    req["conflict"]=False; req["resolvedAt"]=now(); req["resolution"]="complete"
    req["surplus"]=max(0,committed-req["quantity"])
    self.event(db,"REQUEST_CONFLICT_RESOLVED",rid,req["quantity"],{"option":"complete","committed":committed}); save(db); return self.send(200,req)
   if path.startswith("/deliveries/") and path.endswith("/issue"):
    if actor["role"]!="volunteer": return self.send(403,{"error":"Volunteer access required"})
    tid=path.split("/")[2]; task=next((t for t in db["tasks"] if t["id"]==tid),None)
    if not task: return self.send(404,{"error":"Delivery not found"})
    if task.get("volunteer")!=actor["id"]: return self.send(403,{"error":"This task is assigned to another volunteer"})
    if task["status"] not in ("CLAIMED","PICKED_UP","IN_TRANSIT"): return self.send(409,{"error":"Issues can only be reported on an active pickup"})
    category=data.get("category"); description=str(data.get("description","")).strip()
    if category not in ("DELAY","MISSING_ITEMS","DAMAGE","WRONG_DESTINATION","OTHER") or not description or len(description)>500:
     return self.send(422,{"error":"Choose a valid issue type and enter a description of at most 500 characters"})
    issue={"id":str(uuid.uuid4()),"category":category,"description":description,"reportedBy":actor["id"],"reportedAt":now()}
    task.setdefault("issues",[]).append(issue); self.event(db,"DELIVERY_ISSUE_REPORTED",tid,0,{"issueId":issue["id"],"category":category,"description":description}); save(db); return self.send(201,issue)
   if path.startswith("/pickups/") and path.endswith("/claim"):
    if actor["role"]!="volunteer": return self.send(403,{"error":"Volunteer access required"})
    tid=path.split("/")[2]; task=next((t for t in db["tasks"] if t["id"]==tid),None)
    if not task: return self.send(404,{"error":"Pickup task not found"})
    if task["status"]=="CLAIMED" and task.get("volunteer")==actor["id"]: return self.send(200,task)
    if task["status"]!="AVAILABLE": return self.send(409,{"error":"This pickup was already claimed by another volunteer"})
    task.update({"status":"CLAIMED","volunteer":actor["id"],"claimedAt":now(),"version":task["version"]+1}); self.event(db,"PICKUP_CLAIMED",tid,task["quantity"],{"volunteer":actor["id"]}); save(db); return self.send(200,task)
   if path.startswith("/deliveries/") and path.endswith("/confirm"):
    if actor["role"]!="shelter": return self.send(403,{"error":"Shelter access required"})
    tid=path.split("/")[2]; task=next((t for t in db["tasks"] if t["id"]==tid),None)
    if not task: return self.send(404,{"error":"Delivery not found"})
    req=next(r for r in db["requests"] if r["id"]==task["requestId"])
    if req["shelter"]!=actor["name"]: return self.send(403,{"error":"This delivery belongs to another shelter"})
    if task["status"]=="CONFIRMED": return self.send(200,task)
    if task["status"]!="DELIVERED": return self.send(409,{"error":"Delivery has not arrived yet"})
    try: confirmed_qty=int(data.get("quantity",task["quantity"]))
    except (ValueError,TypeError): return self.send(400,{"error":"Confirmed quantity must be a whole number"})
    if confirmed_qty<0 or confirmed_qty>task["quantity"]: return self.send(422,{"error":"Confirmed quantity must be between zero and delivered quantity"})
    req["delivered"]-=task["quantity"]; req["accepted"]+=confirmed_qty
    task["status"]="CONFIRMED"; task["confirmedQuantity"]=confirmed_qty; task["discrepancy"]=task["quantity"]-confirmed_qty
    self.event(db,"DELIVERY_CONFIRMED",tid,confirmed_qty,{"delivered":task["quantity"],"discrepancy":task["quantity"]-confirmed_qty}); save(db); return self.send(200,task)
   if path.startswith("/pickups/") and path.endswith("/cancel"):
    tid=path.split("/")[2]; task=next((t for t in db["tasks"] if t["id"]==tid),None)
    if not task: return self.send(404,{"error":"Pickup task not found"})
    if task["status"] not in ("AVAILABLE","CLAIMED"): return self.send(409,{"error":"Only available or claimed pickups can be cancelled"})
    if actor["role"]=="volunteer" and task.get("volunteer")!=actor["id"]: return self.send(403,{"error":"This task is assigned to another volunteer"})
    if actor["role"] not in ("coordinator","volunteer"): return self.send(403,{"error":"Coordinator or assigned volunteer access required"})
    lot=self.task_lot(db,task)
    if not lot: return self.send(409,{"error":"Reserved stock no longer matches this pickup"})
    lot["reserved"]-=task["quantity"]; req=next(r for r in db["requests"] if r["id"]==task["requestId"]); req["reserved"]-=task["quantity"]
    task["status"]="CANCELLED"; task["cancelledAt"]=now(); task["cancelledBy"]=actor["id"]; self.event(db,"PICKUP_CANCELLED",tid,task["quantity"]); save(db); return self.send(200,task)
   if path.startswith("/deliveries/") and path.endswith("/redirect"):
    if actor["role"]!="coordinator": return self.send(403,{"error":"Coordinator access required"})
    tid=path.split("/")[2]; task=next((t for t in db["tasks"] if t["id"]==tid),None)
    if not task: return self.send(404,{"error":"Delivery not found"})
    if task["status"]!="IN_TRANSIT": return self.send(409,{"error":"Only in-transit deliveries can be redirected"})
    target=next((r for r in db["requests"] if r["id"]==data.get("requestId")),None)
    if not target or target["item"]!=task["item"]: return self.send(422,{"error":"Choose a target request for the same item"})
    target_remaining=max(0,target["quantity"]-target["accepted"]-target["inTransit"]-target["reserved"]-target.get("delivered",0))
    if target_remaining<task["quantity"]: return self.send(409,{"error":"Redirect exceeds the target request's remaining need"})
    old=next(r for r in db["requests"] if r["id"]==task["requestId"])
    old["inTransit"]-=task["quantity"]; target["inTransit"]+=task["quantity"]
    task["redirectHistory"]=task.get("redirectHistory",[])+[{"fromRequestId":task["requestId"],"toRequestId":target["id"],"at":now()}]
    task["requestId"]=target["id"]; task["shelter"]=target["shelter"]; task["status"]="IN_TRANSIT"; task["redirectedAt"]=now()
    self.event(db,"DELIVERY_REDIRECTED",tid,task["quantity"],{"targetRequestId":target["id"]}); save(db); return self.send(200,task)
   if path.startswith("/deliveries/") and path.endswith("/return"):
    if actor["role"]!="coordinator": return self.send(403,{"error":"Coordinator access required"})
    tid=path.split("/")[2]; task=next((t for t in db["tasks"] if t["id"]==tid),None)
    if not task: return self.send(404,{"error":"Delivery not found"})
    if task["status"]!="IN_TRANSIT": return self.send(409,{"error":"Only in-transit deliveries can be returned"})
    req=next(r for r in db["requests"] if r["id"]==task["requestId"]); req["inTransit"]-=task["quantity"]
    task["status"]="RETURNED"; task["returnedAt"]=now()
    returned_lot={"id":"lot-"+uuid.uuid4().hex[:8],"centre":"Returned goods - awaiting verification","item":task["item"],"physical":task["quantity"],"reserved":0,"condition":"Unverified","verified":False,"status":"PENDING_VERIFICATION","sourceTaskId":tid}; db["lots"].append(returned_lot)
    self.event(db,"DELIVERY_RETURNED",tid,task["quantity"],{"lotId":returned_lot["id"]}); save(db); return self.send(200,{"task":task,"returnLot":returned_lot})
   if path.startswith("/pickups/") and path.endswith("/pickup"):
    tid=path.split("/")[2]; task=next((t for t in db["tasks"] if t["id"]==tid),None)
    if not task: return self.send(404,{"error":"Pickup task not found"})
    if actor["role"]!="volunteer" or task.get("volunteer")!=actor["id"]: return self.send(403,{"error":"This task is assigned to another volunteer"})
    if task["status"]!="CLAIMED": return self.send(409,{"error":"Pickup must be claimed before physical pickup"})
    lot=self.task_lot(db,task)
    if not lot: return self.send(409,{"error":"Reserved lot no longer matches pickup"})
    lot["reserved"]-=task["quantity"]; lot["physical"]-=task["quantity"]; req=next(r for r in db["requests"] if r["id"]==task["requestId"]); req["reserved"]-=task["quantity"]; req["inTransit"]+=task["quantity"]
    task["status"]="PICKED_UP"; task["version"]+=1; self.event(db,"PICKED_UP",tid,task["quantity"]); save(db); return self.send(200,task)
   if path.startswith("/deliveries/") and path.endswith("/transit"):
    tid=path.split("/")[2]; task=next((t for t in db["tasks"] if t["id"]==tid),None)
    if not task: return self.send(404,{"error":"Delivery not found"})
    if actor["role"]!="volunteer" or task.get("volunteer")!=actor["id"]: return self.send(403,{"error":"This task is assigned to another volunteer"})
    if task["status"]!="PICKED_UP": return self.send(409,{"error":"Delivery must be picked up first"})
    task["status"]="IN_TRANSIT"; task["version"]+=1; self.event(db,"IN_TRANSIT",tid,task["quantity"]); save(db); return self.send(200,task)
   if path.startswith("/deliveries/") and path.endswith("/complete"):
    tid=path.split("/")[2]; task=next((t for t in db["tasks"] if t["id"]==tid),None)
    if not task: return self.send(404,{"error":"Delivery not found"})
    if actor["role"]!="volunteer" or task.get("volunteer")!=actor["id"]: return self.send(403,{"error":"This task is assigned to another volunteer"})
    if task["status"]!="IN_TRANSIT": return self.send(409,{"error":"Delivery must be in transit first"})
    req=next(r for r in db["requests"] if r["id"]==task["requestId"]); req["inTransit"]-=task["quantity"]; req.setdefault("delivered",0); req["delivered"]+=task["quantity"]
    task["status"]="DELIVERED"; task["version"]+=1; self.event(db,"DELIVERED",tid,task["quantity"]); save(db); return self.send(200,task)
   if path.startswith("/pickups/") and path.endswith("/advance"):
    if actor["role"]!="volunteer": return self.send(403,{"error":"Volunteer access required"})
    tid=path.split("/")[2]; task=next((t for t in db["tasks"] if t["id"]==tid),None)
    if not task: return self.send(404,{"error":"Pickup task not found"})
    if task.get("volunteer")!=actor["id"]: return self.send(403,{"error":"This task is assigned to another volunteer"})
    nxt={"CLAIMED":"PICKED_UP","PICKED_UP":"IN_TRANSIT","IN_TRANSIT":"DELIVERED"}.get(task["status"])
    if not nxt: return self.send(409,{"error":"Task cannot advance from its current state"})
    task["status"]=nxt; task["version"]+=1
    if nxt=="PICKED_UP":
     lot=self.task_lot(db,task)
     if not lot: return self.send(409,{"error":"Reserved lot no longer matches pickup"})
     lot["reserved"]-=task["quantity"]; lot["physical"]-=task["quantity"]
     req=next(r for r in db["requests"] if r["id"]==task["requestId"]); req["reserved"]-=task["quantity"]; req["inTransit"]+=task["quantity"]
    if nxt=="DELIVERED":
     req=next(r for r in db["requests"] if r["id"]==task["requestId"]); req["inTransit"]-=task["quantity"]; req.setdefault("delivered",0); req["delivered"]+=task["quantity"]
    self.event(db,nxt,tid,task["quantity"]); save(db); return self.send(200,task)
   return self.send(404,{"error":"Endpoint not found"})
 def do_PATCH(self):
  if not valid_origin(self.headers.get("Origin")): return self.send(403,{"error":"Origin is not allowed"})
  with LOCK, STATE_WRITE_LOCK:
   try: data=self.body()
   except ValueError as e: return self.send(400,{"error":str(e)})
   db=load(); actor=self.actor(db); path=urlparse(self.path).path
   if not actor: return self.send(401,{"error":"Unknown demo identity"})
   if path.startswith("/requests/"):
    if actor["role"] not in ("shelter","coordinator"): return self.send(403,{"error":"Shelter or coordinator access required"})
    req=next((r for r in db["requests"] if r["id"]==path.split("/")[2]),None)
    if not req: return self.send(404,{"error":"Request not found"})
    if actor["role"]=="shelter" and req["shelter"]!=actor["name"]: return self.send(403,{"error":"This request belongs to another shelter"})
    if data.get("expectedVersion")!=req["version"]: return self.send(409,{"error":"Request changed since you opened it. Refresh and try again.","currentVersion":req["version"]})
    committed=req["accepted"]+req["inTransit"]
    try: new_quantity=int(data.get("quantity",req["quantity"]))
    except (TypeError,ValueError): return self.send(400,{"error":"Quantity must be a whole number"})
    if new_quantity<1: return self.send(422,{"error":"Requested quantity must be positive"})
    outstanding=max(0,new_quantity-committed)
    excess=max(0,req["reserved"]-outstanding); released=0
    for task in db["tasks"]:
     if task["requestId"]!=req["id"] or task["status"] not in ("AVAILABLE","CLAIMED") or excess==0: continue
     lot=self.task_lot(db,task); release=min(excess,task["quantity"])
     if not lot or lot["reserved"]<release: return self.send(409,{"error":"Reserved stock no longer matches this request"})
     lot["reserved"]-=release; req["reserved"]-=release; released+=release; excess-=release
     remaining_task_quantity=task["quantity"]-release
     task["version"]=task.get("version",1)+1
     if remaining_task_quantity==0:
      task["status"]="CANCELLED"; task["cancelledAt"]=now(); task["cancelledBy"]=actor["id"]
     else: task["quantity"]=remaining_task_quantity
     self.event(db,"RESERVATION_REDUCED",task["id"],release,{"requestId":req["id"],"lotId":lot["id"],"remainingTaskQuantity":remaining_task_quantity})
    if excess: return self.send(409,{"error":"Unpicked reservations could not be safely reconciled"})
    req["quantity"]=new_quantity
    req["urgency"]=data.get("urgency",req["urgency"]); req["needBy"]=data.get("needBy",req["needBy"]); req["version"]+=1
    req["conflict"]=committed>req["quantity"]
    req["surplus"]=max(0,committed-req["quantity"])
    self.event(db,"REQUEST_UPDATED",req["id"],req["quantity"],{"version":req["version"],"committed":committed,"releasedReserved":released}); save(db); return self.send(200,{**req,"committed":committed,"surplus":max(0,committed-req["quantity"]),"releasedReserved":released})
   return self.send(404,{"error":"Endpoint not found"})

def main():
 if len(sys.argv)>1:
  if sys.argv[1]=="create-admin": return create_admin()
  raise SystemExit("Usage: python app.py [create-admin]")
 print("Blanket Run local API at http://localhost:8000 (local account authentication)")
 ThreadingHTTPServer(("127.0.0.1",8000),API).serve_forever()
if __name__=="__main__": main()
