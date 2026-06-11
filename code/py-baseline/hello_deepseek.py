import os
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()  # 读 .env,等同 TS 的 import 'dotenv/config'

client = OpenAI(
    api_key=os.environ["DEEPSEEK_API_KEY"],
    base_url=os.environ["DEEPSEEK_BASE_URL"],
)

response = client.chat.completions.create(
    model="deepseek-chat",
    messages=[
        {"role": "system", "content": "You are a helpful assistant."},
        {"role": "user", "content": "用一句话介绍你自己,中文回答"},
    ],
)

print("Model:", response.choices[0].message.content)
