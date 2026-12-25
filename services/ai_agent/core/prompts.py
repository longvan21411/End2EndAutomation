from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder

inference_prompt = ChatPromptTemplate.from_messages(
    [
        ("system", "Answer the user's question clearly. If you are unsure, say so."),
        MessagesPlaceholder("history", optional=True),
        ("human", "{prompt}"),
    ]
)
