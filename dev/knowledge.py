"""Reviewed French summaries of university extension sources; lexical retrieval."""
import math
import re
import unicodedata
from collections import Counter

SOURCES = [
 dict(id='S1',title='Bacterial spot of tomato and pepper',publisher='University of Minnesota Extension',url='https://extension.umn.edu/agriculture/specialty-crops/vegetable-farming/disease-management/bacterial-spot-of-tomato-and-pepper',topics=['bacterial'],text='La tache bactérienne touche tomate et poivron. Chaleur et humidité favorisent sa diffusion par éclaboussures, outils et manipulation. Utiliser des semences et plants sains, éviter l’aspersion et le travail sur feuillage mouillé, nettoyer les outils, retirer les résidus et repousses. Des variétés résistantes existent. La prévention est essentielle : un plant infecté ne se guérit pas. Une résistance au cuivre est documentée ; ne pas supposer qu’un traitement sera efficace.'),
 dict(id='S2',title='Tomato leaf spot diseases',publisher='University of Minnesota Extension',url='https://extension.umn.edu/garden-and-home/yard-and-garden/gardening-in-minnesota/yard-and-garden-problems/tomato-leaf-spot-diseases',topics=['early','septoria','healthy'],text='Alternariose et septoriose peuvent être difficiles à distinguer au début. Sur tomate, limiter les éclaboussures par un paillage, arroser au pied et améliorer l’aération par espacement et tuteurage. Retirer précocement les feuilles tachées sans enlever plus d’un tiers du feuillage. Pratiquer la rotation et ne pas conserver les graines des plants infectés. Ces mesures culturales limitent les nouvelles infections ; beaucoup de tomates de jardin ne nécessitent pas de fongicide.'),
 dict(id='S3',title='Early Blight — Potato',publisher='University of California IPM',url='https://ipm.ucanr.edu/agriculture/potato/early-blight/',topics=['potato_early'],text='L’alternariose de la pomme de terre atteint surtout les feuilles âgées et les plantes stressées. Les lésions brunes peuvent présenter des anneaux concentriques. Maintenir une fertilisation et une irrigation adaptées et maîtriser les autres ravageurs pour réduire le stress. Surveiller régulièrement les symptômes et noter leur évolution. Une intervention fongicide n’est justifiée que si la maladie apparaît assez tôt pour entraîner une perte économique ; la décision dépend du contexte de culture.'),
 dict(id='S4',title='Late Blight on Tomatoes and Potatoes',publisher='University of Massachusetts Amherst',url='https://www.umass.edu/agriculture-food-environment/ht/home-lawn-garden/fact-sheets/late-blight-on-tomatoes-potatoes',topics=['late'],text='Le mildiou de la tomate et de la pomme de terre, causé par Phytophthora infestans, peut se propager rapidement. Rechercher de grandes lésions irrégulières brunâtres, parfois un duvet blanc sous la feuille en ambiance humide, et des atteintes des tiges. Il peut être confondu avec l’alternariose ou la septoriose. Faire confirmer rapidement une suspicion et surveiller les plants voisins. Les tubercules infectés et repousses de pomme de terre peuvent constituer des sources de contamination. Utiliser des plants de pomme de terre provenant d’un fournisseur fiable, inspecter les tubercules avant plantation, éliminer les repousses et choisir des variétés résistantes lorsqu’elles sont disponibles.'),
 dict(id='S5',title='Tomato leaf mold',publisher='University of Minnesota Extension',url='https://extension.umn.edu/agriculture/specialty-crops/vegetable-farming/disease-management/tomato-leaf-mold',topics=['mold'],text='La cladosporiose est favorisée par une forte humidité, surtout sous serre ou tunnel. Des plages jaunâtres au-dessus des feuilles correspondent à un feutrage olive sous la feuille. Ventiler, espacer et palisser les plants, utiliser le goutte-à-goutte et éviter de mouiller le feuillage. Réduire la condensation, nettoyer le matériel et éliminer les résidus de culture. La résistance variétale dépend des races du pathogène ; elle ne remplace pas la gestion de l’humidité.'),
 dict(id='S6',title='Spider Mites',publisher='University of California IPM',url='https://ipm.ucanr.edu/home-and-landscape/spider-mites/',topics=['mites'],text='Les acariens provoquent de petites ponctuations claires, parfois un bronzage et des toiles. Inspecter le dessous des feuilles avec une loupe pour confirmer leur présence. Réduire le stress hydrique et la poussière, préserver les prédateurs naturels. Certains insecticides à large spectre détruisent ces auxiliaires et aggravent les infestations. Les huiles ou savons insecticides peuvent être envisagés selon l’étiquette ; éviter leur application par forte chaleur ou sur une plante stressée par la sécheresse.'),
 dict(id='S7',title='Target Spot of Tomato in Florida',publisher='University of Florida IFAS',url='https://ask.ifas.ufl.edu/publication/pp351',topics=['target'],text='Pour les taches cibles de la tomate, démarrer avec des plants sains, alterner avec des cultures non solanacées et supprimer adventices, repousses et résidus pouvant abriter le pathogène. En Floride, la protection fongicide préventive constitue un élément important de la gestion, mais le contrôle reste difficile quand les conditions favorisent la maladie. Cette référence régionale ne constitue pas une homologation de produits au Maroc.'),
 dict(id='S8',title='Tomato Yellow Leaf Curl',publisher='University of California IPM',url='https://ipm.ucanr.edu/agriculture/tomato/tomato-yellow-leaf-curl/',topics=['curl'],text='Le TYLCV entraîne jaunissement, enroulement des feuilles et nanisme. Il est transmis notamment par les aleurodes Bemisia et les plants infectés. Utiliser des variétés résistantes et des plants indemnes de virus et d’aleurodes, surveiller les vecteurs, envisager des filets adaptés, gérer les adventices et éviter les nouvelles plantations près de foyers. Lorsque l’incidence est faible, l’élimination des plants malades limite les sources de virus. Faire confirmer l’identification.'),
 dict(id='S9',title='Tomato viruses',publisher='University of Minnesota Extension',url='https://extension.umn.edu/agriculture/specialty-crops/vegetable-farming/disease-management/tomato-viruses',topics=['mosaic'],text='Les virus de la tomate peuvent provoquer mosaïque vert clair et foncé, feuilles déformées, nanisme et altérations des fruits. Des symptômes semblables ont plusieurs causes ; une analyse de laboratoire est nécessaire pour identifier le virus. Il n’existe pas de traitement curatif des viroses. La gestion vise à éviter la propagation : plants et semences sains, variétés résistantes, hygiène des mains et des outils et retrait des plants infectés selon le diagnostic.'),
]
for source in SOURCES:
    source.update(reviewed_at='2026-11-24',language='fr',kind='Synthèse française vérifiée',region='Référence universitaire américaine ; adapter aux conditions locales')

CATALOG = {
 'Pepper__bell___Bacterial_spot': ('Poivron','Tache bactérienne','bacterial'),
 'Pepper__bell___healthy': ('Poivron','Feuille saine','healthy'),
 'Potato___Early_blight': ('Pomme de terre','Alternariose','potato_early'),
 'Potato___Late_blight': ('Pomme de terre','Mildiou','late'),
 'Potato___healthy': ('Pomme de terre','Feuille saine','healthy'),
 'Tomato_Bacterial_spot': ('Tomate','Tache bactérienne','bacterial'),
 'Tomato_Early_blight': ('Tomate','Alternariose','early'),
 'Tomato_Late_blight': ('Tomate','Mildiou','late'),
 'Tomato_Leaf_Mold': ('Tomate','Cladosporiose','mold'),
 'Tomato_Septoria_leaf_spot': ('Tomate','Septoriose','septoria'),
 'Tomato_Spider_mites_Two_spotted_spider_mite': ('Tomate','Acariens à deux points','mites'),
 'Tomato__Target_Spot': ('Tomate','Taches cibles','target'),
 'Tomato__Tomato_YellowLeaf__Curl_Virus': ('Tomate','Virus des feuilles jaunes en cuillère','curl'),
 'Tomato__Tomato_mosaic_virus': ('Tomate','Virus de la mosaïque','mosaic'),
 'Tomato_healthy': ('Tomate','Feuille saine','healthy')}


def tokens(text):
    text=unicodedata.normalize('NFKD',str(text)).encode('ascii','ignore').decode().lower()
    stop={'les','des','une','pour','dans','avec','sur','que','est','qui','mes','mon','comment','cette','ces','quoi','faire','maladie','plante','solution','traitement'}
    return [t for t in re.findall(r'[a-z0-9]+',text) if len(t)>2 and t not in stop]


def search(query, class_name=None, limit=4):
    topic=CATALOG.get(class_name, ('','',''))[2]
    q=tokens(query)
    aliases={'mildiou':'late','alternariose':'early','cladosporiose':'mold','septoriose':'septoria','acarien':'mites','acariens':'mites','araignee':'mites','cibles':'target','tylcv':'curl','cuillere':'curl','mosaique':'mosaic','bacterienne':'bacterial'}
    topics={aliases[t] for t in q if t in aliases}
    if topic: topics.add(topic)
    results=[]
    for source in SOURCES:
        counts=Counter(tokens(source['title']+' '+source['text']))
        score=sum(math.log(1+counts[t]) for t in q)
        if topics.intersection(source['topics']):score+=12
        if score>0:results.append({**source,'relevance':round(score,3)})
    return sorted(results,key=lambda r:r['relevance'],reverse=True)[:limit]
