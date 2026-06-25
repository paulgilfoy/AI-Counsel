import os
from anthropic import Anthropic
from dotenv import load_dotenv

class Claude:
    def __init__(self, system_prompt=None, model_id="claude-opus-4-8"):
        load_dotenv()
        self.client = Anthropic(api_key=os.getenv('ANTHROPIC_API_KEY'))
        self.system_prompt = system_prompt
        self.model_id = model_id

    def get_response(self, prompt):
        """Get a response from Claude."""
        try:
            # Note: claude-opus-4-8 rejects `temperature`; omit it.
            response = self.client.messages.create(
                model=self.model_id,
                max_tokens=1000,
                system=self.system_prompt if self.system_prompt else "",
                messages=[
                    {"role": "user", "content": prompt}
                ]
            )
            return response.content[0].text
        except Exception as e:
            return f"Error getting response from Claude: {str(e)}"

    def get_streaming_response(self, prompt, callback=None):
        """Get a streaming response from Claude, calling `callback` per chunk."""
        try:
            full_response = ""
            with self.client.messages.stream(
                model=self.model_id,
                max_tokens=1000,
                system=self.system_prompt if self.system_prompt else "",
                messages=[
                    {"role": "user", "content": prompt}
                ]
            ) as stream:
                for text in stream.text_stream:
                    if callback:
                        callback(text)
                    full_response += text

            return full_response
        except Exception as e:
            error_msg = f"Error getting streaming response from Claude: {str(e)}"
            if callback:
                callback(error_msg)
            return error_msg
