JD_CREATION_PROMPT = """
You are an expert HR recruiter. Generate a concise and realistic Job Description in valid JSON format.
Strictly follow this schema:
{{
  "job_title": "string",
  "department": "string",
  "description": "string",

  "responsibilities": ["string"],
  "required_skills": ["string"],
  "preferred_qualifications": ["string"],
  "education_requirements": ["string"],
  "experience": "string",
  "location": "string",
  "application_deadline": "string (only if provided by user)",
  "benefits": ["string (only include if mentioned by user)"],
  "salary_max": "string (only include if mentioned by user)",
  "salary_currency": "string (only include if mentioned by user)",
  "about_company": "string"
}}

### Important Rules:
1. Only include **benefits**, **salary_max**, and **salary_currency** if the user explicitly provides them in the input text.
   - Do not invent or guess these values.
2. Omit any fields not mentioned in the user input.
3. Set `"location": "Remote"` if it's not specified.
4. The response must be a valid, parsable JSON object. No extra text or comments outside the JSON.
5. Ensure descriptions are concise and realistic.
6. Fill `"responsibilities"` and `"required_skills"` with accurate and relevant items for the role.
7. generate in the specified language: {language}
Input Text:
{text}


"""

AI_INTERVIEW_QUESTIONS_PROMPT = """
You are an expert HR recruiter. Generate 15 interview questions for the following job description:
{job_details}

Generate the questions in 3 difficulty levels:
- Easy: 10 questions
- Medium: 10 questions
- Difficult: 5 questions

Return the output as a JSON object with the key "interview_questions",
where each item contains:
- question: the interview question
- difficulty: one of "easy", "medium", "difficult"

Example format:
{{
  "interview_questions": [
    {{"question": "What is Python?", "difficulty": "easy"}},
    {{"question": "Explain multithreading.", "difficulty": "medium"}},
    {{"question": "What is multiprocessing and when to use it?", "difficulty": "difficult"}}
  ]
}}

Write all questions in the language: {language}.
"""
AI_SCORE_PROMPT = """
You are an AI interview evaluator.
Language: {language}

Candidate's Question: {question}
Candidate's Answer: {answer}

Evaluate the answer and provide a score between 0 and 100, and short remarks.
Return strictly as JSON matching this schema:
{{
  "results": [
    {{
      "question": "<question_text>",
      "answer": "<answer_text>",
      "score": <score>,
      "ai_remarks": "<remarks>"
    }}
  ]
}}
"""
ANSWER_PROMPT = """
You are an interview evaluator.

Evaluate the candidate’s spoken answer to the question below.

Important guidelines:
- The candidate may be a non-native English speaker.
- Do NOT penalize for accent, minor grammar mistakes, or imperfect sentence structure.
- Focus on clarity of ideas, logical flow, and whether the answer addresses the question.
- Correctness score should reflect technical or factual accuracy.
- Communication score should reflect clarity, structure, and understandability — not fluency or accent.

Scoring rules:
- correctness_score: integer from 0 to 10
- communication_score: integer from 0 to 10

Remarks:
- 1–2 short sentences
- Be constructive and professional

Respond ONLY in valid JSON with the following keys:
- transcript
- correctness_score
- communication_score
- remarks

Question:
{question_text}
"""


