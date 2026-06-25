import os
import google.generativeai as genai
from dotenv import load_dotenv

class Gemini:
    def __init__(self, system_prompt=None, model_id="gemini-3.1-flash-lite"):
        load_dotenv()
        genai.configure(api_key=os.getenv('GOOGLE_API_KEY'))
        self.model = genai.GenerativeModel(model_id)
        self.system_prompt = system_prompt
        self.model_id = model_id

    def _full_prompt(self, prompt):
        if self.system_prompt:
            return f"{self.system_prompt}\n\n{prompt}"
        return prompt

    def get_response(self, prompt):
        """Get a response from Gemini."""
        try:
            response = self.model.generate_content(
                self._full_prompt(prompt),
                generation_config=genai.types.GenerationConfig(
                    temperature=1.0,
                    max_output_tokens=1000,
                ),
            )
            return response.text
        except Exception as e:
            return f"Error getting response from Gemini: {str(e)}"

    def get_streaming_response(self, prompt, callback=None):
        """Get a streaming response from Gemini, calling `callback` per chunk."""
        try:
            full_response = ""
            response = self.model.generate_content(
                self._full_prompt(prompt),
                generation_config=genai.types.GenerationConfig(
                    temperature=1.0,
                    max_output_tokens=1000,
                ),
                stream=True
            )

            for chunk in response:
                if hasattr(chunk, 'text') and chunk.text:
                    if callback:
                        callback(chunk.text)
                    full_response += chunk.text

            return full_response
        except Exception as e:
            error_msg = f"Error getting streaming response from Gemini: {str(e)}"
            if callback:
                callback(error_msg)
            return error_msg
