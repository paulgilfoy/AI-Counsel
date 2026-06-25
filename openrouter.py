import os
from openai import OpenAI
from dotenv import load_dotenv

class OpenRouter:
    def __init__(self, system_prompt=None, model_id=None):
        load_dotenv()
        self.system_prompt = system_prompt
        # Pick any model from https://openrouter.ai/models. Falls back to the
        # OPENROUTER_MODEL env var so the model can be chosen entirely from .env.
        self.model_id = model_id or os.getenv('OPENROUTER_MODEL')
        self.client = OpenAI(
            api_key=os.getenv('OPENROUTER_API_KEY'),
            base_url="https://openrouter.ai/api/v1",
        )

    def _messages(self, prompt):
        messages = []
        if self.system_prompt:
            messages.append({"role": "system", "content": self.system_prompt})
        messages.append({"role": "user", "content": prompt})
        return messages

    def get_response(self, prompt):
        """Get a response from the configured OpenRouter model."""
        try:
            response = self.client.chat.completions.create(
                model=self.model_id,
                messages=self._messages(prompt),
                stream=False
            )
            return response.choices[0].message.content
        except Exception as e:
            return f"Error getting response from OpenRouter: {str(e)}"

    def get_streaming_response(self, prompt, callback=None):
        """Get a streaming response from OpenRouter, calling `callback` per chunk."""
        try:
            stream = self.client.chat.completions.create(
                model=self.model_id,
                messages=self._messages(prompt),
                stream=True
            )

            full_response = ""
            for chunk in stream:
                if chunk.choices[0].delta.content:
                    content = chunk.choices[0].delta.content
                    if callback:
                        callback(content)
                    full_response += content

            return full_response
        except Exception as e:
            error_msg = f"Error getting streaming response from OpenRouter: {str(e)}"
            if callback:
                callback(error_msg)
            return error_msg
