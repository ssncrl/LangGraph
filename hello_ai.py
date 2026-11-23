from dotenv import load_dotenv
from langchain_groq import ChatGroq
load_dotenv()   # reads GROQ_API_KEY from the .env file
# Model names change over time. Current list: https://console.groq.com/docs/models
llm = ChatGroq(model="openai/gpt-oss-120b")
answer = llm.invoke("In one sentence, what is a unit test?")
print(answer.content)