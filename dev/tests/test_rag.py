import os
import tempfile
import unittest
from unittest.mock import patch

os.environ['AGRIAI_DATA']=tempfile.mkdtemp(prefix='aura-tests-')
import knowledge
import rag
import storage

class RetrievalTests(unittest.TestCase):
    def test_disease_queries(self):
        for question,expected in [('mildiou tomate','S4'),('cladosporiose serre','S5'),('acariens tomate','S6'),('virus mosaique','S9'),('taches cibles','S7'),('TYLCV','S8'),('tache bacterienne poivron','S1'),('septoriose tomate','S2')]:
            with self.subTest(question=question):self.assertEqual(knowledge.search(question)[0]['id'],expected)
    def test_class_coverage(self):
        for name,(_,_,topic) in knowledge.CATALOG.items():
            if topic=='healthy':continue
            self.assertIn(topic,knowledge.search('Que faire ?',name)[0]['topics'])
    def test_unknown_question(self):
        with patch.object(rag,'configuration',return_value={'api_key':''}):
            response=rag.chat('Quelle est la capitale de la France ?')
        self.assertEqual(response['sources'],[])
        self.assertIn('Précisez',response['answer'])
    def test_no_key_documentary(self):
        with patch.object(rag,'configuration',return_value={'api_key':''}):response=rag.chat('Comment limiter le mildiou ?')
        self.assertEqual(response['mode'],'documentary')
        self.assertIn('[S4]',response['answer'])
    def test_tool_loop_and_citations(self):
        calls=[{'role':'assistant','content':None,'tool_calls':[{'id':'tool1','type':'function','function':{'name':'read_source','arguments':'{"source_id":"S4"}'},'extra_content':{'google':{'thought_signature':'test-signature'}}}]},{'role':'assistant','content':'Faites confirmer rapidement une suspicion de mildiou. [S4]'}]
        with patch.object(rag,'configuration',return_value={'api_key':'test'}),patch.object(rag,'completion',side_effect=calls) as model:
            response=rag.chat('Que faire contre le mildiou ?')
        self.assertEqual(response['mode'],'agentic')
        self.assertEqual(response['sources'][0]['id'],'S4')
        self.assertEqual(model.call_count,2)
        self.assertIn('extra_content',model.call_args[0][0][-2]['tool_calls'][0])
    def test_reject_fabricated_citation(self):
        with patch.object(rag,'configuration',return_value={'api_key':'test'}),patch.object(rag,'completion',return_value={'content':'Conseil inventé [S999]' }):
            response=rag.chat('mildiou')
        self.assertEqual(response['mode'],'documentary')
        self.assertNotIn('Conseil inventé',response['answer'])
    def test_quota_fallback(self):
        with patch.object(rag,'configuration',return_value={'api_key':'test'}),patch.object(rag,'completion',side_effect=ValueError('Quota Gemini atteint.')):
            response=rag.chat('mildiou')
        self.assertEqual(response['mode'],'documentary')
        self.assertIn('Quota',response['notice'])
    def test_loop_is_bounded(self):
        call={'role':'assistant','content':None,'tool_calls':[{'id':'t','type':'function','function':{'name':'search_knowledge','arguments':'{"query":"mildiou"}'}}]}
        with patch.object(rag,'configuration',return_value={'api_key':'test'}),patch.object(rag,'completion',return_value=call) as model:
            response=rag.chat('mildiou')
        self.assertLessEqual(model.call_count,4)
        self.assertEqual(response['mode'],'documentary')
    def test_missing_detection(self):
        with self.assertRaises(ValueError):rag.chat('mildiou','does-not-exist')
    def test_healthy_is_not_diagnosis(self):
        with patch.object(rag,'detection',return_value={'class_name':'Tomato_healthy','healthy':True}),patch.object(rag,'configuration',return_value={'api_key':''}):
            response=rag.chat('Que faire ?','test')
        self.assertIn('ne garantit pas',response['answer'])

class StorageTests(unittest.TestCase):
    def test_admin_password(self):
        token=storage.login('test-password-123',setup=True)
        self.assertTrue(storage.authenticated(token))
        self.assertFalse(storage.authenticated('invalid'))
        with self.assertRaises(ValueError):storage.login('bad-password')
        with self.assertRaises(ValueError):storage.login('test-password-123',setup=True)
        self.assertNotIn('test-password-123',storage.CONFIG.read_text())
        self.assertEqual(storage.CONFIG.stat().st_mode & 0o777,0o600)
    def test_record_persistence_and_review(self):
        result={'class_name':'Tomato_healthy','confidence':.9,'top_k':[]}
        identity=storage.add_detection('leaf.jpg',result,b'image')
        self.assertEqual(storage.detection(identity)['plant'],'Tomate')
        storage.review(identity,'reviewed')
        self.assertEqual(storage.detection(identity)['review'],'reviewed')
        self.assertEqual(storage.thumbnail(identity),b'image')
        with self.assertRaises(ValueError):storage.review(identity,'unsafe')

if __name__=='__main__':unittest.main()
