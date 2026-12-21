"""AURA REST API v1, dashboard and compatibility routes for the virtual drone."""
import argparse
import csv
import io
import os
import re
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal
from urllib.parse import unquote, urlencode, urlsplit

from fastapi import FastAPI, Depends, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool
from PIL import Image, ImageOps, UnidentifiedImageError
import storage
import rag
import report
from knowledge import SOURCES, CATALOG

ROOT=Path(__file__).resolve().parent
LIMIT=10*1024*1024
chat_slots=threading.BoundedSemaphore(2)
auth_lock=threading.Lock()
attempts=[]


@asynccontextmanager
async def lifespan(app):
    import inference
    app.state.cnn=inference
    yield


app=FastAPI(title='AgriAI AURA REST API',version='1.0.0',description='Détections CNN, authentification et assistant RAG Gemini. Les routes v1 sont utilisées par Streamlit.',lifespan=lifespan)


@app.middleware('http')
async def local_boundary(request:Request,call_next):
    hostname=urlsplit('http://'+request.headers.get('host','')).hostname
    if hostname not in ('localhost','127.0.0.1','testserver'):
        return JSONResponse({'error':'Hôte refusé.'},status_code=403)
    if request.method not in ('GET','HEAD','OPTIONS'):
        origin=request.headers.get('origin')
        if origin and origin!='http://'+request.headers.get('host',''):
            return JSONResponse({'error':'Origine refusée.'},status_code=403)
        try:length=int(request.headers.get('content-length','0'))
        except ValueError:return JSONResponse({'error':'Taille invalide.'},status_code=400)
        maximum=LIMIT if request.url.path in ('/api/predict','/api/v1/detections') else 32000
        if length>maximum:return JSONResponse({'error':'Requête trop volumineuse.'},status_code=413)
    response=await call_next(request)
    response.headers.update({'Cache-Control':'no-store','X-Content-Type-Options':'nosniff','X-Frame-Options':'DENY','Referrer-Policy':'same-origin'})
    return response


@app.exception_handler(HTTPException)
async def http_error(request,error):return JSONResponse({'error':error.detail},status_code=error.status_code)


@app.exception_handler(RequestValidationError)
async def validation_error(request,error):
    # Do not reflect submitted passwords or API keys in validation errors.
    return JSONResponse({'error':'Champs invalides. Vérifiez les valeurs et leur longueur.'},status_code=422)


@app.exception_handler(ValueError)
async def value_error(request,error):return JSONResponse({'error':str(error)},status_code=400)


def require_admin(request:Request):
    if not storage.authenticated(request.cookies.get('aura_session','')):
        raise HTTPException(401,'Connectez-vous à l’administration.')


class Payload(BaseModel):
    model_config=ConfigDict(extra='forbid')

class Credentials(Payload):
    password:str=Field(min_length=1,max_length=256)

class Settings(Payload):
    model:str=Field(default=rag.DEFAULT_MODEL,pattern=r'^gemini-[a-zA-Z0-9._-]{1,100}$')
    api_key:str=Field(default='',max_length=300)
    clear_key:bool=False

class ReportSettings(Payload):
    report_model:str=Field(default='',pattern=r'^(gemini-[a-zA-Z0-9._-]{1,100})?$')
    endpoint:str=Field(default='',max_length=2000)
    endpoint_token:str=Field(default='',max_length=2000)
    clear_endpoint_token:bool=False

class Review(Payload):
    id:str=Field(min_length=1,max_length=64)
    review:Literal['pending','reviewed']

class Message(Payload):
    role:Literal['user','assistant']
    content:str=Field(max_length=12000)

class ChatRequest(Payload):
    question:str=Field(min_length=1,max_length=2000)
    detection_id:str|None=Field(default=None,max_length=64)
    history:list[Message]=Field(default_factory=list,max_length=6)

class ChatResponse(BaseModel):
    answer:str
    mode:Literal['agentic','documentary']
    notice:str
    sources:list[dict]
    trace:list[dict]


@app.get('/api/health',include_in_schema=False)
@app.get('/api/v1/health',tags=['System'])
def health(request:Request):
    cnn=request.app.state.cnn
    return {'status':'ready','model':'plant_cnn','classes':cnn.classes,'image_size':cnn.size,'api_version':'1.0.0'}


@app.get('/api/auth/status',include_in_schema=False)
@app.get('/api/v1/auth/session',tags=['Authentication'])
def session(request:Request):
    return {'setup_required':not bool(storage.settings().get('password_hash')),'authenticated':storage.authenticated(request.cookies.get('aura_session',''))}


def authenticate(body,response,setup=False):
    now=time.monotonic()
    with auth_lock:
        attempts[:]=[t for t in attempts if now-t<60]
        if len(attempts)>=10:raise HTTPException(429,'Trop de tentatives. Réessayez dans une minute.')
        attempts.append(now)
    token=storage.login(body.password,setup=setup)
    response.set_cookie('aura_session',token,httponly=True,samesite='strict',max_age=28800,path='/')
    return {'ok':True}


@app.post('/api/auth/setup',include_in_schema=False)
@app.post('/api/v1/auth/account',status_code=201,tags=['Authentication'])
def setup(body:Credentials,response:Response):return authenticate(body,response,True)


@app.post('/api/auth/login',include_in_schema=False)
@app.post('/api/v1/auth/session',tags=['Authentication'])
def login(body:Credentials,response:Response):return authenticate(body,response)


@app.post('/api/auth/logout',include_in_schema=False)
@app.delete('/api/v1/auth/session',tags=['Authentication'])
def logout(request:Request,response:Response):
    with storage.session_lock:storage.sessions.pop(request.cookies.get('aura_session',''),None)
    response.delete_cookie('aura_session',path='/',httponly=True,samesite='strict')
    return {'ok':True}


@app.get('/api/admin/detections',include_in_schema=False,dependencies=[Depends(require_admin)])
@app.get('/api/v1/detections',tags=['Detections'],dependencies=[Depends(require_admin)])
def detections():return {'detections':storage.detections(),'catalog':{k:dict(zip(('plant','disease','topic'),v)) for k,v in CATALOG.items()}}


@app.get('/api/v1/detections/{identity}',tags=['Detections'],dependencies=[Depends(require_admin)])
def detection(identity:str):
    result=storage.detection(identity)
    if not result:raise HTTPException(404,'Détection introuvable.')
    return result


def save_prediction(cnn,data,filename):
    try:
        result=cnn.predict(data)
        with Image.open(io.BytesIO(data)) as img:
            img=ImageOps.exif_transpose(img).convert('RGB');img.thumbnail((360,360))
            buffer=io.BytesIO();img.save(buffer,format='JPEG',quality=80)
    except (ValueError,OSError,Image.DecompressionBombError,UnidentifiedImageError):
        raise HTTPException(400,'Image invalide ou trop grande (25 MP maximum).') from None
    identity=storage.add_detection(filename,result,buffer.getvalue())
    return {**result,'detection_id':identity}


@app.post('/api/predict',include_in_schema=False)
@app.post('/api/v1/detections',status_code=201,tags=['Detections'],description='Corps binaire JPG, PNG ou WebP, 10 Mo maximum. Nom facultatif dans X-Filename.')
async def predict(request:Request):
    data=bytearray()
    async for chunk in request.stream():
        data.extend(chunk)
        if len(data)>LIMIT:raise HTTPException(413,'Image supérieure à 10 Mo.')
    if not data:raise HTTPException(413,'Image vide.')
    filename=Path(unquote(request.headers.get('x-filename','Photo'))).name[:240]
    return await run_in_threadpool(save_prediction,request.app.state.cnn,bytes(data),filename)


@app.get('/api/admin/thumbnail/{identity}',include_in_schema=False,dependencies=[Depends(require_admin)])
@app.get('/api/v1/detections/{identity}/thumbnail',tags=['Detections'],dependencies=[Depends(require_admin)])
def thumbnail(identity:str):
    data=storage.thumbnail(identity)
    if not data:raise HTTPException(404,'Image introuvable.')
    return Response(data,media_type='image/jpeg')


@app.patch('/api/v1/detections/{identity}',tags=['Detections'],dependencies=[Depends(require_admin)])
def patch_detection(identity:str,body:Review):
    if identity!=body.id:raise HTTPException(400,'Identifiants incompatibles.')
    storage.review(identity,body.review)
    return storage.detection(identity)


@app.post('/api/admin/review',include_in_schema=False,dependencies=[Depends(require_admin)])
def review(body:Review):
    storage.review(body.id,body.review)
    return {'ok':True}


@app.get('/api/admin/export',include_in_schema=False,dependencies=[Depends(require_admin)])
@app.get('/api/v1/exports/detections.csv',tags=['Detections'],dependencies=[Depends(require_admin)])
def export():
    out=io.StringIO();writer=csv.writer(out)
    writer.writerow(['id','date_utc','fichier','plante','maladie','score','revue'])
    for row in storage.detections():
        filename=row['filename']
        if filename.lstrip().startswith(('=','+','-','@')):filename="'"+filename
        writer.writerow([row['id'],row['created_at'],filename,row['plant'],row['disease'],row['confidence'],row['review']])
    return Response('\ufeff'+out.getvalue(),media_type='text/csv',headers={'Content-Disposition':'attachment; filename=aura-detections.csv'})


@app.get('/api/admin/sources',include_in_schema=False,dependencies=[Depends(require_admin)])
@app.get('/api/v1/sources',tags=['Knowledge'],dependencies=[Depends(require_admin)])
def sources():return {'sources':SOURCES}


@app.get('/api/admin/settings',include_in_schema=False,dependencies=[Depends(require_admin)])
@app.get('/api/v1/configuration',tags=['Configuration'],dependencies=[Depends(require_admin)])
def configuration():
    cfg=rag.configuration()
    return {'provider':'Gemini','model':cfg['model'],'configured':bool(cfg['api_key'])}


@app.post('/api/admin/settings',include_in_schema=False,dependencies=[Depends(require_admin)])
@app.put('/api/v1/configuration',tags=['Configuration'],dependencies=[Depends(require_admin)])
def save_configuration(body:Settings):
    values={'model':body.model}
    if body.clear_key:values['gemini_key']=''
    elif body.api_key:
        if any(c.isspace() for c in body.api_key):raise HTTPException(400,'Clé invalide.')
        values['gemini_key']=body.api_key
    storage.save_settings(values)
    return {'ok':True,'configured':bool(rag.configuration()['api_key'])}


@app.post('/api/admin/test-gemini',include_in_schema=False,dependencies=[Depends(require_admin)])
@app.post('/api/v1/configuration/test',tags=['Configuration'],dependencies=[Depends(require_admin)])
def test_gemini():return {'ok':bool(rag.completion([{'role':'user','content':'Réponds uniquement OK.'}]).get('content'))}


@app.post('/api/admin/chat',include_in_schema=False,dependencies=[Depends(require_admin)],response_model=ChatResponse)
@app.post('/api/v1/chat/messages',tags=['Assistant'],dependencies=[Depends(require_admin)],response_model=ChatResponse)
def chat(body:ChatRequest):
    if not chat_slots.acquire(blocking=False):raise HTTPException(429,'Un échange est en cours. Réessayez dans un instant.')
    try:return rag.chat(body.question,body.detection_id,[m.model_dump() for m in body.history])
    finally:chat_slots.release()


@app.get('/api/v1/reports/settings',tags=['Reports'],dependencies=[Depends(require_admin)])
def report_settings():return report.public_configuration()


@app.post('/api/v1/reports/settings',tags=['Reports'],dependencies=[Depends(require_admin)])
def save_report_settings(body:ReportSettings):
    values={'report_model':body.report_model,'report_endpoint':report.check_endpoint(body.endpoint.strip())}
    if body.clear_endpoint_token:values['report_endpoint_token']=''
    elif body.endpoint_token:
        if any(c.isspace() for c in body.endpoint_token.strip()):raise HTTPException(400,'Jeton invalide.')
        values['report_endpoint_token']=body.endpoint_token.strip()
    storage.save_settings(values)
    return {'ok':True,**report.public_configuration()}


@app.post('/api/v1/reports/settings/test',tags=['Reports'],dependencies=[Depends(require_admin)])
def test_gemini_report():return report.test_gemini()


@app.post('/api/v1/reports/detections/{identity}',tags=['Reports'],dependencies=[Depends(require_admin)],description='Gemini rédige le rapport PDF d’une analyse, puis il est envoyé à l’endpoint configuré.')
def send_detection_report(identity:str):return report.generate_and_send('detection',identity)


@app.post('/api/v1/reports/summary',tags=['Reports'],dependencies=[Depends(require_admin)],description='Gemini rédige le bilan PDF de toutes les analyses, puis il est envoyé à l’endpoint configuré.')
def send_summary_report():return report.generate_and_send('summary')


@app.get('/api/v1/reports/files/{filename}',tags=['Reports'],dependencies=[Depends(require_admin)])
def report_pdf(filename:str):
    try:path=report.report_file(filename)
    except FileNotFoundError:raise HTTPException(404,'Rapport introuvable.') from None
    return FileResponse(path,media_type='application/pdf',filename=filename)


@app.get('/assistant',include_in_schema=False)
def assistant(request:Request,detection_id:str|None=None):
    host=urlsplit('http://'+request.headers['host']).hostname
    port=int(os.environ.get('AURA_CHAT_PORT','8501'))
    query='?'+urlencode({'detection_id':detection_id}) if detection_id else ''
    return RedirectResponse(f'http://{host}:{port}/{query}',status_code=307)


FILES = {
    '': 'dashboard.html',
    'admin': 'dashboard.html',
    'explore': 'index.html',
    'index.html': 'index.html',
    **{name: name for name in (
        'dashboard.css', 'dashboard.js', 'studio.css', 'app.js', 'style.css',
        'field3d.js', 'vendor/three.module.js', 'vendor/three.core.js',
        'vendor/dm-sans.woff2', 'vendor/LICENSE-dm-sans',
        'vendor/feuille.webp', 'vendor/parcelle.webp',
        'vendor/zone-a.jpg', 'vendor/zone-b.jpg', 'vendor/zone-c.jpg',
    )},
}

@app.get('/{path:path}',include_in_schema=False)
def static(path:str):
    if path not in FILES:raise HTTPException(404,'Page introuvable.')
    return FileResponse(ROOT/FILES[path])


if __name__=='__main__':
    import uvicorn
    parser=argparse.ArgumentParser()
    parser.add_argument('--port',type=int,default=8000)
    args=parser.parse_args()
    uvicorn.run(app,host='127.0.0.1',port=args.port,workers=1,log_level='info')
