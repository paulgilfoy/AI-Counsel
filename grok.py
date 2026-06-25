import os
from openai import OpenAI
from dotenv import load_dotenv

class Grok:
    def __init__(self, system_prompt=None, model_id="grok-4"):
        load_dotenv()
        self.system_prompt = system_prompt or "You are Grok, a chatbot inspired by the Hitchhiker's Guide to the Galaxy."
        self.model_id = model_id
        self.client = OpenAI(
            api_key=os.getenv('XAI_API_KEY'),
            base_url="https://api.x.ai/v1",
        )

    def _messages(self, prompt):
        return [
            {"role": "system", "content": self.system_prompt},
            {"role": "user", "content": prompt},
        ]

    def get_response(self, prompt):
        """Get a response from Grok using the X.AI API."""
        try:
            response = self.client.chat.completions.create(
                model=self.model_id,
                messages=self._messages(prompt),
                stream=False
            )
            return response.choices[0].message.content
        except Exception as e:
            return f"Error getting response from Grok: {str(e)}"

    def get_streaming_response(self, prompt, callback=None):
        """Get a streaming response from Grok, calling `callback` per chunk."""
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
            error_msg = f"Error getting streaming response from Grok: {str(e)}"
            if callback:
                callback(error_msg)
            return error_msg
