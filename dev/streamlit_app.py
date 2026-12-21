"""Streamlit UI. All authentication, detections and RAG go through REST, not SQLite."""
import html
import io
import os
from pathlib import Path
from urllib.parse import urlsplit
import requests
import streamlit as st

API=os.environ.get('AURA_API_URL','http://127.0.0.1:8000').rstrip('/')
ROOT=Path(__file__).resolve().parent
st.set_page_config(page_title='AURA · Assistant agronomique',page_icon='🌱',layout='wide',initial_sidebar_state='expanded')
st.markdown('<style>'+ (ROOT/'streamlit.css').read_text()+'</style>',unsafe_allow_html=True)


class APIError(Exception):pass


def client():
    if 'api_session' not in st.session_state:
        session=requests.Session()
        # Browser cookies are host-scoped and shared across the two local ports.
        token=st.context.cookies.get('aura_session')
        if token:
            session.cookies.set('aura_session',token,domain=urlsplit(API).hostname,path='/')
        st.session_state.api_session=session
    return st.session_state.api_session


def request(method,path,body=None,binary=False,**kwargs):
    try:
        response=client().request(method,API+'/api/v1'+path,json=body,timeout=(5,190),**kwargs)
    except requests.RequestException:
        raise APIError('Le service AURA ne répond pas. Vérifiez que le serveur API est démarré.') from None
    if not response.ok:
        try:message=response.json().get('error','La requête a échoué.')
        except ValueError:message='Réponse inattendue du service AURA.'
        raise APIError(message)
    return response.content if binary else response.json()


def tag(text):
    st.markdown('<div class="overline">'+html.escape(text)+'</div>',unsafe_allow_html=True)


def render_response(result):
    st.caption('AURA · '+('GEMINI / RAG' if result['mode']=='agentic' else 'RECHERCHE DOCUMENTAIRE'))
    # Plain text keeps model output from embedding remote images or arbitrary HTML.
    st.markdown('<div class="answer-body">'+html.escape(result['answer'])+'</div>',unsafe_allow_html=True)
    st.caption(result['notice'])
    if result['sources']:
        with st.expander(f"Sources consultées · {len(result['sources'])}",expanded=True):
            for source in result['sources']:
                st.markdown(f"**[{source['id']}] {source['title']}**")
                st.caption(source['publisher'])
                st.link_button('Lire la source ↗',source['url'])
    with st.expander('Parcours de recherche'):
        for step in result['trace']:
            st.markdown('**'+step['step']+'**')
            st.caption(step['detail'])


with st.sidebar:
    st.markdown('<a class="aura-brand" href="'+API+'" target="_self"><span>◈</span> agri<span class="word-ai">ai</span><small>AURA · CROP INTELLIGENCE</small></a>',unsafe_allow_html=True)
    st.link_button('← Retour au tableau de bord',API,use_container_width=True)

try:
    status=request('GET','/auth/session')
except APIError as error:
    st.error(str(error));st.stop()

if not status['authenticated']:
    with st.container(key='login'):
        tag('VOTRE ESPACE AGRONOMIQUE')
        st.title('Les bonnes informations.\nAu bon moment.')
        st.write('Connectez-vous avec votre compte administrateur AURA pour retrouver vos observations et votre assistant.')
        if status['setup_required']:st.info('Premier accès : choisissez un mot de passe de 10 caractères minimum.')
        with st.form('authentication',clear_on_submit=True):
            password=st.text_input('Mot de passe administrateur',type='password',max_chars=256)
            submitted=st.form_submit_button('Créer mon accès' if status['setup_required'] else 'Se connecter',type='primary',use_container_width=True)
        if submitted:
            try:
                request('POST','/auth/account' if status['setup_required'] else '/auth/session',{'password':password})
                st.rerun()
            except APIError as error:st.error(str(error))
        st.caption('Le même compte protège le dashboard et l’assistant. Aucune clé Gemini n’est demandée ici.')
    st.stop()

try:
    data=request('GET','/detections')
    cfg=request('GET','/configuration')
except APIError as error:
    st.error(str(error));st.stop()

records=data['detections']
record_map={record['id']:record for record in records}
st.session_state.setdefault('threads',{})
if 'next_selection' in st.session_state:
    st.session_state.selected_detection=st.session_state.pop('next_selection')
if 'selected_detection' not in st.session_state:
    query=st.query_params.get('detection_id','')
    st.session_state.selected_detection=query if query in record_map else ''
if st.session_state.selected_detection not in record_map:st.session_state.selected_detection=''

with st.sidebar:
    st.divider()
    tag('CONTEXTE DE LA CONVERSATION')
    selection=st.selectbox('Observation à examiner',['']+list(record_map),format_func=lambda key:f"{record_map[key]['plant']} · {record_map[key]['disease']}" if key else 'Question générale',key='selected_detection')
    selected=record_map.get(selection)
    if selected:
        try:st.image(request('GET',f'/detections/{selection}/thumbnail',binary=True),width=230)
        except APIError:st.caption('Miniature indisponible')
        st.markdown('**'+selected['disease']+'**')
        st.metric('Score du CNN',f"{selected['confidence']*100:.1f} %")
        st.caption('Prédiction à confirmer · '+selected['plant'])
    else:
        st.markdown('<div class="context-placeholder"><span>⌘</span><b>Votre observation, en contexte.</b><p>Sélectionnez une feuille pour explorer sa classe prédite et son score.</p></div>',unsafe_allow_html=True)
    with st.expander('Analyser une nouvelle feuille'):
        photo=st.file_uploader('JPG, PNG ou WebP · 10 Mo maximum',type=['jpg','jpeg','png','webp'])
        if st.button('Analyser et ajouter au carnet',disabled=photo is None,use_container_width=True):
            from urllib.parse import quote
            try:
                with st.spinner('Analyse CNN en cours…'):
                    result=request('POST','/detections',data=photo.getvalue(),headers={'Content-Type':photo.type,'X-Filename':quote(photo.name)})
                st.query_params['detection_id']=result['detection_id']
                # Widget state cannot be changed after rendering; apply next rerun.
                st.session_state.next_selection=result['detection_id']
                st.rerun()
            except APIError as error:st.error(str(error))
    st.divider()
    tag('VOTRE ASSISTANT')
    st.markdown('🟢 **Gemini configuré**' if cfg['configured'] else '◌ **Mode documentaire**')
    st.caption(cfg['model'] if cfg['configured'] else 'Les fiches restent disponibles sans clé API.')
    st.link_button('Configurer Gemini ↗',API+'/#settings',use_container_width=True)
    st.caption('Les photos restent sur votre ordinateur. Gemini reçoit uniquement le texte et les informations de la détection sélectionnée.')
    if st.button('Se déconnecter',use_container_width=True):
        try:request('DELETE','/auth/session')
        except APIError:pass
        st.session_state.clear();st.rerun()

thread=st.session_state.threads.setdefault(selection,[])
left,right=st.columns([4,1],vertical_alignment='center')
with left:
    tag('AURA ASSISTANT / AGRONOMIE DOCUMENTÉE')
    st.markdown('<h1 class="page-title">Comprendre. Prévenir. <span>Agir.</span></h1>',unsafe_allow_html=True)
    st.markdown('<p class="page-description">Un espace pour transformer vos observations en décisions éclairées.</p>',unsafe_allow_html=True)
with right:
    if st.button('＋ Nouvel échange',use_container_width=True):
        st.session_state.threads[selection]=[];st.rerun()

st.markdown('<div class="trust-strip"><span>◈ &nbsp; Sources universitaires</span><span>↗ &nbsp; Conseils traçables</span><span>◎ &nbsp; Contexte de vos cultures</span></div>',unsafe_allow_html=True)
if not cfg['configured']:
    st.caption('MODE DOCUMENTAIRE · Configurez Gemini pour activer les recherches pilotées par le modèle.')

conversation,insights=st.columns([3.5,1.1],gap='large')
prompt=None
with conversation:
    if not thread:
        with st.container(key='welcome'):
            st.markdown('<div class="welcome-symbol">✳</div>',unsafe_allow_html=True)
            st.markdown('## Que vous disent vos cultures ?')
            st.write('Décrivez un symptôme, explorez une détection ou cherchez comment limiter une maladie. Chaque conseil reste relié à ses sources.')
            suggestions=['Comment limiter le mildiou sur tomate ?','Que faire contre les acariens ?','Peut-on guérir le virus de la mosaïque ?']
            if selected:suggestions[0]='Que signifie cette prédiction et quelles actions envisager ?'
            for i,text in enumerate(suggestions):
                if st.button(text+'  ↗',key=f'prompt_{i}',use_container_width=True):prompt=text
    for entry in thread:
        with st.chat_message(entry['role'],avatar='🌱' if entry['role']=='assistant' else '👤'):
            if entry['role']=='assistant':render_response(entry['result'])
            else:st.markdown('<div class="answer-body">'+html.escape(entry['content'])+'</div>',unsafe_allow_html=True)

with insights:
    with st.container(border=True):
        tag('DU CONSTAT À L’ACTION')
        st.markdown('### Une méthode claire.')
        for number,title,description in [('01','Observer','La plante, les symptômes et le score du CNN.'),('02','Rechercher','Les références pertinentes dans notre bibliothèque.'),('03','Comprendre','Les actions possibles et les points à confirmer.')]:
            st.markdown(f'<div class="method-step"><span>{number}</span><div><b>{title}</b><p>{description}</p></div></div>',unsafe_allow_html=True)
    with st.container(border=True):
        tag('LA BIBLIOTHÈQUE AURA')
        st.markdown('### 9 références.\n3 cultures.')
        st.caption('Tomate · Pomme de terre · Poivron')
        st.link_button('Explorer les sources ↗',API+'/#sources',use_container_width=True)
        st.caption('Des synthèses françaises de sources universitaires. À adapter aux conditions de votre exploitation.')
    if thread:
        report='AURA — échange documentaire\n\n'+'\n\n'.join((e['role'].upper()+'\n'+e['content']+('\nSources :\n'+'\n'.join(s['url'] for s in e['result']['sources']) if e['role']=='assistant' else '')) for e in thread)
        st.download_button('Télécharger cet échange ↓',report,file_name='aura-conversation.txt',mime='text/plain',use_container_width=True)

question=st.chat_input('Posez votre question sur une plante ou une maladie…',max_chars=2000)
prompt=question or prompt
if prompt:
    history=[{'role':e['role'],'content':e['content'][:12000]} for e in thread[-6:]]
    thread.append({'role':'user','content':prompt})
    with conversation:
        with st.chat_message('user'):st.write(prompt)
        with st.status('AURA consulte les informations pertinentes…',expanded=True) as progress:
            st.write('Recherche dans la base documentaire et prise en compte de votre observation.')
            try:
                result=request('POST','/chat/messages',{'question':prompt,'detection_id':selection or None,'history':history})
                thread.append({'role':'assistant','content':result['answer'],'result':result})
                progress.update(label='Réponse documentée disponible',state='complete')
                st.rerun()
            except APIError as error:
                thread.pop()
                progress.update(label='La requête n’a pas abouti',state='error')
                st.error(str(error))

st.caption('AURA accompagne l’observation. Une prédiction CNN et un conseil documentaire ne remplacent pas un diagnostic agronomique.')
