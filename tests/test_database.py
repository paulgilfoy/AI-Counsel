import os
import tempfile
import unittest

from database import Database


class TestDatabase(unittest.TestCase):
    def setUp(self):
        """Each test gets its own throwaway SQLite file."""
        fd, self.path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        self.db = Database(path=self.path)

    def tearDown(self):
        self.db.conn.close()
        os.remove(self.path)

    def test_upsert_and_get_model(self):
        self.db.upsert_model('Claude', {
            'provider': 'Anthropic',
            'model_id': 'claude-opus-4-8',
            'avatar': 'Claude.png',
            'system_prompt': 'You are Claude',
            'is_active': 1,
        })
        model = self.db.get_model('Claude')
        self.assertIsNotNone(model)
        self.assertEqual(model['provider'], 'Anthropic')
        self.assertEqual(model['model_id'], 'claude-opus-4-8')
        self.assertEqual(model['system_prompt'], 'You are Claude')
        self.assertIn('updated_at', model)

    def test_upsert_is_idempotent(self):
        self.db.upsert_model('Claude', {'model_id': 'a'})
        self.db.upsert_model('Claude', {'model_id': 'b'})
        self.assertEqual(len(self.db.get_all_models()), 1)
        self.assertEqual(self.db.get_model('Claude')['model_id'], 'b')

    def test_set_and_get_prompts(self):
        self.db.upsert_model('Claude', {'system_prompt': 'old'})
        self.db.upsert_model('Gemini', {'system_prompt': 'gem'})
        self.db.set_prompt('Claude', 'new prompt')
        prompts = self.db.get_prompts()
        self.assertEqual(prompts['Claude'], 'new prompt')
        self.assertEqual(prompts['Gemini'], 'gem')

    def test_create_and_get_discussion(self):
        self.db.create_discussion('d1', 'Test Topic', ['Claude', 'Gemini'])
        d = self.db.get_discussion('d1')
        self.assertEqual(d['topic'], 'Test Topic')
        self.assertEqual(d['active_models'], ['Claude', 'Gemini'])
        self.assertEqual(d['status'], 'in_progress')
        self.assertEqual(d['results'], [])

    def test_add_round(self):
        self.db.create_discussion('d1', 'Topic', ['Claude'])
        self.db.add_round('d1', {'Claude': 'first'})
        self.db.add_round('d1', {'Claude': 'second'})
        d = self.db.get_discussion('d1')
        self.assertEqual(len(d['results']), 2)
        self.assertEqual(d['results'][0]['Claude'], 'first')
        self.assertEqual(d['results'][1]['Claude'], 'second')

    def test_update_status(self):
        self.db.create_discussion('d1', 'Topic', ['Claude'])
        self.db.update_status('d1', 'complete')
        self.assertEqual(self.db.get_discussion('d1')['status'], 'complete')

    def test_get_all_discussions(self):
        self.db.create_discussion('d1', 'Topic 1', ['Claude'])
        self.db.create_discussion('d2', 'Topic 2', ['Gemini'])
        discussions = self.db.get_all_discussions()
        self.assertEqual(len(discussions), 2)

    def test_get_missing_returns_none(self):
        self.assertIsNone(self.db.get_model('Nope'))
        self.assertIsNone(self.db.get_discussion('nope'))


if __name__ == '__main__':
    unittest.main()
