"""Core council logic: build the model clients and run discussion rounds.

Model IDs and default identities come from models_config.MODELS (the single
source of truth). Current per-model system prompts can be overridden at runtime
(e.g. from the database) without restarting.
"""

from concurrent.futures import ThreadPoolExecutor

from chatgpt import ChatGPT
from claude import Claude
from gemini import Gemini
from grok import Grok
from llama import Llama
from openrouter import OpenRouter
from models_config import MODELS, default_prompts

# Friendly name -> client class
MODEL_CLASSES = {
    'ChatGPT': ChatGPT,
    'Claude': Claude,
    'Gemini': Gemini,
    'Grok': Grok,
    'Llama': Llama,
    'OpenRouter': OpenRouter,
}

# Kept for backwards compatibility (app.py / tests import this).
DEFAULT_SYSTEM_PROMPTS = default_prompts()

INITIAL_PROMPT_TEMPLATE = """ Please provide your initial thoughts on this problem: {topic}
Consider:
1. Key aspects of the problem that demand attention, based on your expertise.
2. Potential approaches or solutions, grounded in logical reasoning or examples. Think from First Principles.
3. Unique insights that challenge conventional assumptions or reveal overlooked opportunities.
Bring your distinct perspective to the table. Keep your response concise (100-200 words) but thorough."""

FOLLOW_UP_PROMPT_TEMPLATE = """You are a member of a brilliant team tasked with solving complex problems.
Review the previous discussion: {context}

Based on your expertise:
1. Analyze the perspectives shared, pinpointing areas of agreement and disagreement with clear reasoning.
2. Build upon or challenge specific ideas, highlighting strengths, flaws, or gaps, and offering your distinct take. Avoid groupthink.
3. Propose next steps or refined solutions, integrating the discussion into a sharper, more actionable plan.
4. If your thinking has shifted, explain how and why, tying it to the group's input.

Think critically, challenge assumptions. Be rigorous, and keep your response concise (200-400 words) but thorough. Optionally, pose a question to the group to deepen the discussion."""


class AICouncil:
    def __init__(self, system_prompts=None):
        """Build a client for each configured model.

        Args:
            system_prompts: optional {name: prompt} overrides. Missing names fall
                back to the default identity from models_config.
        """
        prompts = DEFAULT_SYSTEM_PROMPTS.copy()
        if system_prompts:
            prompts.update({n: p for n, p in system_prompts.items() if n in MODEL_CLASSES})

        self.system_prompts = {}
        self.models = {}
        for name, model_class in MODEL_CLASSES.items():
            try:
                self.models[name] = model_class(
                    system_prompt=prompts.get(name),
                    model_id=MODELS[name]["model_id"],
                )
                self.system_prompts[name] = prompts.get(name)
            except Exception as e:
                print(f"Warning: could not initialize model {name}: {e}")

    # --- prompt management -------------------------------------------------
    def update_system_prompt(self, name, new_prompt):
        """Update one model's identity, rebuilding just that client."""
        if name not in MODEL_CLASSES:
            return False
        try:
            self.models[name] = MODEL_CLASSES[name](
                system_prompt=new_prompt,
                model_id=MODELS[name]["model_id"],
            )
            self.system_prompts[name] = new_prompt
            return True
        except Exception as e:
            print(f"Error reinitializing model {name}: {e}")
            return False

    def update_all_system_prompts(self, new_prompts):
        for name, prompt in (new_prompts or {}).items():
            self.update_system_prompt(name, prompt)

    # --- discussion --------------------------------------------------------
    def _resolve_active(self, active_models):
        if active_models is None:
            return list(self.models.keys())
        return [n for n in active_models if n in self.models]

    def prompt_for_round(self, prior_results, topic=None, user_contribution=None):
        """Build the single prompt sent to every model for the next round."""
        if not prior_results:
            return INITIAL_PROMPT_TEMPLATE.format(topic=topic)
        return FOLLOW_UP_PROMPT_TEMPLATE.format(
            context=self.get_discussion_context(prior_results, user_contribution)
        )

    def answer(self, name, prompt):
        """One model's response to a prompt."""
        return self.models[name].get_response(prompt)

    def run_round(self, active_models, prompt):
        """Call all active models concurrently. Returns {name: response}."""
        active = self._resolve_active(active_models)
        responses = {}
        if not active:
            return responses
        with ThreadPoolExecutor(max_workers=len(active)) as pool:
            futures = {pool.submit(self.answer, name, prompt): name for name in active}
            for future in futures:
                name = futures[future]
                responses[name] = future.result()
        return responses

    def discuss_topic(self, topic, active_models=None, rounds=1):
        """Run `rounds` rounds on `topic`. Returns a list of {name: response}."""
        discussion = []
        for _ in range(rounds):
            prompt = self.prompt_for_round(discussion, topic=topic)
            discussion.append(self.run_round(active_models, prompt))
        return discussion

    def continue_discussion(self, discussion, active_models=None, user_contribution=None):
        """Run one more round given prior results. Returns {name: response}."""
        prompt = self.prompt_for_round(discussion, user_contribution=user_contribution)
        return self.run_round(active_models, prompt)

    def get_discussion_context(self, discussion, user_contribution=None):
        """Format prior rounds (list of {name: response}) into a context string."""
        context = "Previous discussion:\n"
        for round_results in discussion:
            for name, response in round_results.items():
                context += f"\n{name}: {response}\n"
        if user_contribution:
            context += f"\nUser contribution: {user_contribution}\n"
        return context
