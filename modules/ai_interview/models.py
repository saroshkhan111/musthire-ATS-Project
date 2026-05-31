CREATE_AI_INTERVIEW_QUESTIONS_TABLE = """
CREATE TABLE IF NOT EXISTS mh_ai_interview_qa (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    application_id UUID NOT NULL,
    questions TEXT NOT NULL,
    answer TEXT,
    score INTEGER NOT NULL DEFAULT 0,
    ai_remarks TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
"""

CREATE_AI_INTERVIEW_QA1_TABLE = """
CREATE TABLE IF NOT EXISTS mh_ai_interview_qa1 (
    id UUID PRIMARY KEY,
    application_id UUID NOT NULL,
    interview_id UUID,
    questions TEXT NOT NULL,
    answer TEXT NOT NULL,
    answer_url TEXT,
    score INTEGER NOT NULL DEFAULT 0,
    ai_remarks TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
"""

INSERT_AI_INTERVIEW_QA1_QUERY = """
INSERT INTO mh_ai_interview_qa1 (
    application_id,
    interview_id,
    questions,
    answer,
    answer_url,
    score,
    ai_remarks
) VALUES (%s, %s, %s, %s, %s, %s, %s)
RETURNING id;
"""

GET_AI_INTERVIEW_QA1_QUERY = """
SELECT * FROM mh_ai_interview_qa1 WHERE application_id = %s;
"""

# ============================================================
# AI INTERVIEW ANSWERS TABLE (for detailed answer storage)
# ============================================================
CREATE_AI_INTERVIEW_ANSWERS_TABLE = """
CREATE TABLE IF NOT EXISTS ai_interview_answers (
    id UUID PRIMARY KEY,
    application_id UUID NOT NULL,
    interview_id UUID NOT NULL,
    question TEXT NOT NULL,
    answer_transcription TEXT,
    answer_url TEXT NOT NULL,
    answer_score INTEGER,
    communication_score INTEGER,
    ai_remarks TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    difficulty VARCHAR(255)
);

CREATE INDEX IF NOT EXISTS idx_ai_interview_answers_application_id ON ai_interview_answers (application_id);
CREATE INDEX IF NOT EXISTS idx_ai_interview_answers_interview_id ON ai_interview_answers (interview_id);
"""

INSERT_AI_INTERVIEW_ANSWER = """
INSERT INTO ai_interview_answers
(id, application_id, interview_id, question, difficulty, answer_transcription, answer_url, answer_score, communication_score, ai_remarks, created_at)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
RETURNING id, question, difficulty, answer_transcription, answer_url, answer_score, communication_score, ai_remarks, created_at;
"""

GET_AI_INTERVIEW_ANSWERS_BY_APP = """
SELECT DISTINCT ON (question) 
    id,
    question,
    difficulty,
    answer_transcription,
    answer_url,
    answer_score,
    communication_score,
    ai_remarks
FROM ai_interview_answers
WHERE application_id = %s AND interview_id = %s;
"""

RANDOM_QUESTION = """
SELECT ai_interview_questions FROM mh_jobs WHERE id = %s
"""

INSERT_AI_INTERVIEW_QUESTIONS_QUERY = """
INSERT INTO mh_ai_interview_qa (
    application_id,
    questions,
    answer,
    score,
    ai_remarks
) VALUES (%s, %s, %s, %s, %s)
RETURNING id;
"""

GET_AI_INTERVIEW_QUESTIONS_QUERY = """
SELECT * FROM mh_ai_interview_qa WHERE application_id = %s;
"""

UPDATE_AI_INTERVIEW_QUESTIONS_QUERY = """
UPDATE mh_ai_interview_qa SET answer = %s, score = %s, ai_remarks = %s, updated_at = CURRENT_TIMESTAMP WHERE application_id = %s;
"""

DELETE_AI_INTERVIEW_QUESTIONS_QUERY = """
DELETE FROM mh_ai_interview_qa WHERE application_id = %s;
"""

GET_INTERVIEW_ANSWERS_QUERY = """
SELECT 
    id,
    application_id,
    interview_id,
    question,
    difficulty,
    answer_transcription,
    answer_url,
    answer_score,
    communication_score,
    ai_remarks,
    created_at
FROM ai_interview_answers
WHERE application_id = %s AND interview_id = %s;
"""

# Flag interview as AI interview (toggle via parameter)
SET_AI_INTERVIEW_FLAG_SQL = """
UPDATE public.mh_interviews
SET ai_interview = %(is_ai_interview)s
WHERE application_id = %(application_id)s AND id = %(interview_id)s
RETURNING id, ai_interview;
"""

CHECK_AI_INTERVIEW_FLAG_SQL = """
select ai_interview from mh_interviews where id = %(interview_id)s
"""