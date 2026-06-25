"""Flask app for the AI Council.

Model identity is keyed by friendly name (Claude, ChatGPT, ...) everywhere —
the council, the database, the API, and the frontend all use the same IDs.
Personas are persisted in SQLite and synced into the live council so edits in
the UI actually change what the models receive.
"""

import json
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed

from flask import Flask, render_template, request, jsonify, Response, stream_with_context
from dotenv import load_dotenv

from ai_council import AICouncil
from database import db
from models_config import MODELS

load_dotenv()

app = Flask(__name__)
ai_council = AICouncil()


def _bootstrap():
    """Ensure every registry model exists in the DB, then load saved personas
    into the live council so prompt edits persist across restarts."""
    existing = {m["name"] for m in db.get_all_models()}
    for name, cfg in MODELS.items():
        if name not in existing:
            db.upsert_model(name, {
                "provider": cfg["provider"],
                "model_id": cfg["model_id"],
                "avatar": cfg["avatar"],
                "system_prompt": cfg["default_prompt"],
                "is_active": 1,
            })
    ai_council.update_all_system_prompts(db.get_prompts())


_bootstrap()


def available_models():
    return list(ai_council.models.keys())


def sse(event, data):
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


@app.route('/')
def home():
    return render_template('index.html')


@app.route('/api/models', methods=['GET'])
def get_models():
    """List available council members (friendly names)."""
    return jsonify({'status': 'success', 'models': available_models()})


@app.route('/api/models/defaults', methods=['GET'])
def get_model_defaults():
    """Default (registry) personas, for the 'reset to default' affordance."""
    return jsonify({
        'status': 'success',
        'defaults': {name: cfg['default_prompt'] for name, cfg in MODELS.items()},
    })


@app.route('/api/prompts', methods=['GET'])
def get_prompts():
    """Current personas (DB overrides)."""
    return jsonify({'status': 'success', 'prompts': db.get_prompts()})


@app.route('/api/prompts', methods=['POST'])
def update_prompts():
    """Update one or more personas. Persists to DB *and* the live council."""
    data = request.get_json() or {}
    prompts = data.get('prompts', {})
    if not prompts:
        return jsonify({'status': 'error', 'message': 'No prompts provided'}), 400

    for name, prompt in prompts.items():
        if name in MODELS:
            db.set_prompt(name, prompt)
            ai_council.update_system_prompt(name, prompt)

    return jsonify({'status': 'success', 'message': 'Prompts updated successfully'})


@app.route('/api/chat', methods=['POST'])
def chat():
    """One-shot programmatic endpoint: one round, return responses."""
    data = request.get_json() or {}
    message = data.get('message', '')
    active_models = data.get('active_models', available_models())
    if not message:
        return jsonify({'status': 'error', 'message': 'No message provided'}), 400

    invalid = [m for m in active_models if m not in available_models()]
    if invalid:
        return jsonify({'status': 'error',
                        'message': f'Invalid models specified: {", ".join(invalid)}'}), 400

    responses = ai_council.discuss_topic(message, active_models=active_models, rounds=1)[0]
    return jsonify({'status': 'success', 'responses': responses})


@app.route('/api/discussions', methods=['GET'])
def list_discussions():
    discussions = db.get_all_discussions()
    return jsonify({
        'status': 'success',
        'discussions': [{
            'id': d['discussion_id'],
            'topic': d['topic'],
            'created_at': d['created_at'],
            'rounds': len(d['results']),
            'status': d['status'],
        } for d in discussions],
    })


@app.route('/api/discussions', methods=['POST'])
def start_discussion():
    """Create a discussion record. Rounds are produced by /stream or /continue."""
    data = request.get_json() or {}
    topic = data.get('topic', '')
    active_models = data.get('active_models', available_models())
    if not topic:
        return jsonify({'status': 'error', 'message': 'No topic provided'}), 400

    invalid = [m for m in active_models if m not in available_models()]
    if invalid:
        return jsonify({'status': 'error',
                        'message': f'Invalid models specified: {", ".join(invalid)}'}), 400

    discussion_id = str(uuid.uuid4())
    db.create_discussion(discussion_id, topic, active_models)
    return jsonify({'status': 'success', 'discussion_id': discussion_id})


@app.route('/api/discussions/<discussion_id>', methods=['GET'])
def get_discussion(discussion_id):
    discussion = db.get_discussion(discussion_id)
    if not discussion:
        return jsonify({'status': 'error', 'message': 'Discussion not found'}), 404
    return jsonify({
        'status': 'success',
        'discussion': {
            'id': discussion['discussion_id'],
            'topic': discussion['topic'],
            'created_at': discussion['created_at'],
            'status': discussion['status'],
            'rounds': len(discussion['results']),
            'results': discussion['results'],
        },
    })


@app.route('/api/discussions/<discussion_id>/continue', methods=['POST'])
def continue_discussion(discussion_id):
    """Run one more AI round (no user input). Returns the round's responses."""
    discussion = db.get_discussion(discussion_id)
    if not discussion:
        return jsonify({'status': 'error', 'message': 'Discussion not found'}), 404

    responses = ai_council.continue_discussion(
        discussion['results'], active_models=discussion['active_models'])
    db.add_round(discussion_id, responses)
    return jsonify({'status': 'success', 'discussion_id': discussion_id,
                    'round': len(discussion['results']) + 1, 'results': responses})


@app.route('/api/discussions/<discussion_id>/contribute', methods=['POST'])
def contribute_to_discussion(discussion_id):
    """Add a user message, then run an AI round that incorporates it."""
    discussion = db.get_discussion(discussion_id)
    if not discussion:
        return jsonify({'status': 'error', 'message': 'Discussion not found'}), 404

    contribution = (request.get_json() or {}).get('contribution', '')
    if not contribution:
        return jsonify({'status': 'error', 'message': 'No contribution provided'}), 400

    responses = ai_council.continue_discussion(
        discussion['results'],
        active_models=discussion['active_models'],
        user_contribution=contribution,
    )
    db.add_round(discussion_id, responses)
    return jsonify({'status': 'success', 'discussion_id': discussion_id,
                    'round': len(discussion['results']) + 1, 'results': responses})


@app.route('/api/discussions/<discussion_id>/stream', methods=['GET'])
def stream_discussion(discussion_id):
    """Stream the next round(s) via SSE, emitting per-model start/complete events."""
    discussion = db.get_discussion(discussion_id)
    if not discussion:
        return jsonify({'status': 'error', 'message': 'Discussion not found'}), 404

    try:
        rounds = max(1, int(request.args.get('rounds', 1)))
    except (TypeError, ValueError):
        rounds = 1

    active_models = [m for m in discussion['active_models'] if m in ai_council.models]

    @stream_with_context
    def generate():
        yield sse('stream_start', {'discussion_id': discussion_id, 'rounds_requested': rounds})
        try:
            for _ in range(rounds):
                disc = db.get_discussion(discussion_id)
                prompt = ai_council.prompt_for_round(disc['results'], topic=disc['topic'])

                for name in active_models:
                    yield sse('model_start', {'model': name})

                round_responses = {}
                with ThreadPoolExecutor(max_workers=len(active_models) or 1) as pool:
                    futures = {pool.submit(ai_council.answer, name, prompt): name
                               for name in active_models}
                    for future in as_completed(futures):
                        name = futures[future]
                        response = future.result()
                        round_responses[name] = response
                        yield sse('model_complete', {'model': name, 'response': response})

                db.add_round(discussion_id, round_responses)

            final = db.get_discussion(discussion_id)
            db.update_status(discussion_id, 'complete')
            yield sse('stream_complete',
                      {'rounds': len(final['results']), 'rounds_requested': rounds})
        except Exception as e:
            db.update_status(discussion_id, 'error')
            yield sse('stream_error', {'error': str(e)})

    return Response(generate(), mimetype='text/event-stream')


if __name__ == '__main__':
    app.run(debug=True)
