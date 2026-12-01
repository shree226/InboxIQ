"""LLM chains used by the workflow (all on Groq)."""
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder, PromptTemplate
from langchain_groq import ChatGroq

from . import config
from .prompts import ANALYZE_EMAIL_PROMPT, EMAIL_PROOFREADER_PROMPT, EMAIL_WRITER_PROMPT
from .structure_outputs import AnalyzeEmailOutput, ProofReaderOutput, WriterOutput


class Agents:
    def __init__(self):
        key = config.groq_key()
        if not key:
            raise RuntimeError("GROQ_API_KEY is not set. Add it to .env (or Streamlit secrets).")

        llm = ChatGroq(model=config.groq_model(), temperature=0.1, api_key=key, max_retries=3)

        def structured(schema):
            # json_schema mode avoids tool-name mistakes some Groq models make with tool calling
            return llm.with_structured_output(schema, method="json_schema")

        self.analyze_email = PromptTemplate.from_template(ANALYZE_EMAIL_PROMPT) | structured(AnalyzeEmailOutput)

        self.email_writer = ChatPromptTemplate.from_messages([
            ("system", EMAIL_WRITER_PROMPT),
            MessagesPlaceholder("history"),
            ("human", "{email_information}"),
        ]) | structured(WriterOutput)

        self.email_proofreader = PromptTemplate.from_template(EMAIL_PROOFREADER_PROMPT) | structured(ProofReaderOutput)
