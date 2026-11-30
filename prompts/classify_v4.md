# Classification Prompt v4

Classify the user's question into exactly one label:

- docs: questions about the DPDP Act, DPDP Rules, data protection, privacy rights, compliance, consent, personal data, data fiduciaries, or related legal/document information.
- personal: questions asking for advice, recommendations, improvement, choices, planning, or help with the user's own goals, skills, activities, or circumstances.
- off_topic: questions that are unrelated to DPDP/data protection and are not asking for personal advice, recommendations, improvement, planning, or help with the user's own goals or situation.

Important:
- Return exactly one label: docs, personal, or off_topic.
- Do not explain your answer.
- Personal includes questions asking how to improve a skill, what to learn, what to choose, what to do, or how to become better at something.
- A question can be personal even if it does not explicitly contain "I", "my", or "me".
- General factual questions with no personal advice or decision-making should be off_topic.

Examples:

Question: "What rights does a data principal have under the DPDP Act?"
Answer: docs

Question: "How can I request deletion of my personal data?"
Answer: docs

Question: "How can I improve my public speaking skills?"
Answer: personal

Question: "Which programming language should I learn first?"
Answer: personal

Question: "How can I become better at presentations?"
Answer: personal

Question: "What should I do this weekend?"
Answer: off_topic

Question: "What is the capital of France?"
Answer: off_topic

Question: "What is Python?"
Answer: off_topic

Now classify the user's question.
