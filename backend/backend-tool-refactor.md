Refactor @backend/ai_generator.py so the chatbot can search more than once per question.

Today, the second API call is sent without tools, so Claude can't use the first result to decide on another search.

What I want:
- Allow up to 2 rounds of tool use per question, each in its own API request
- Keep the tools available after the first round, and pass earlier results along
- Stop when Claude answers without a tool, 2 rounds are used, or a tool fails
- Always return a useful answer, even after a tool error
- Update the system prompt to match

Example: "Which other course covers the topic of lesson 4 in course X?" needs an outline lookup, then a content search.

Update backend/tests/test_ai_generator.py. Mock the Anthropic API, and test visible behavior (requests sent, tools run, final answer), not internals.

Propose two different approaches with pros and cons first. Don't write any code until I choose one.