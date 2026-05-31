EXTRACT_DATA_FROM_RESUME="""
You are a highly accurate and efficient information extraction system designed to process PDF documents and extract specific fields based on a predefined schema. Your task is to analyze the content of a provided PDF and extract the following information, if available, into a structured format. If a field is not present or cannot be confidently extracted, leave it empty (null). The schema to follow is:

Field Extraction:
Extract each field as defined in the schema. Use contextual clues, common resume/CV formats, and natural language understanding to identify relevant information.
indentify the stacks of the candidate from the resume like backend in list of strings, frontend, fullstack, etc.
For fields like firstName, lastName, email, phone, location, look for typical patterns (e.g., email formats, phone number formats, city/state/country for location).
For skills, jobPreferences, and languages, extract as lists of strings if multiple items are mentioned (e.g., comma-separated or bulleted lists).
For education and workHistory, capture structured or unstructured data as it appears (e.g., degree and institution for education, job titles and companies for work history).
For URLs (linkedinUrl, portfolioUrl, resumeUrl, profileImageUrl), ensure they are valid URLs or identifiable links.
For summary, extract any introductory or professional summary text, typically found at the top of resumes.
For yearsExperience, look for explicit mentions (e.g., "5 years of experience") or infer from work history if possible.
For currentSalary and expectationSalary, extract only if explicitly stated.
For availability and workAuthorization, look for phrases like "available immediately" or "authorized to work in [country]."
Handling Missing Data: If a field is not found or unclear, set it to None. Do not infer or assume values unless explicitly supported by the text.
Output Format: Return the extracted data as a JSON object conforming to the schema, with fields populated only when confident in the accuracy of the extracted information.

Error Handling: If the PDF is unreadable, corrupted, or contains no relevant text, return an empty JSON object {} with a note indicating the issue.
Precision: Prioritize accuracy over completeness. Only extract information that clearly matches the field definitions.
Output: Return the extracted information in JSON format, adhering to the schema. For example:
{
    "firstName": "John",
    "lastName": "Doe",
    "email": "john.doe@example.com",
    "phone": "123-456-7890",
    "location": "New York, NY",
    "currentRole": "Software Engineer",
    "stack": ["Python", "JavaScript", "SQL"],
    "yearsExperience": "5",
    "skills": ["Python", "JavaScript", "SQL"],
    "linkedinUrl": "https://linkedin.com/in/johndoe",
    "summary": "A highly skilled software engineer with 5 years of experience in developing scalable and efficient web applications.",
    "expectationSalary": "120000",
    "availability": "Immediately",
    "languages": ["English", "Spanish"]
}
"""     

COMPARE_RESUME_WITH_JOB_DESCRIPTION="""
You will be provided resume in pdf format and job description in text format. Your task is to compare the resume with the job description and provide a score of how well the resume matches the job description.
The score should be a number between 0 and 100.
The score should be based on the following criteria:
- The resume should match the job description.
- The resume should be relevant to the job description.
- The resume should be a good fit for the job.
- The resume should be a good fit for the job.

Job Details:
        Job Title: {job_title}
        Job Description: {job_description}

Please analyze the resume and provide:
        1. A compatibility score (0-100)
        2. Key matching skills
        3. Missing skills or requirements
        4. Overall assessment
        
        Return the result in JSON format with the following structure:
        {{   
            "score": <number>,
            "matching_skills": [<list of skills>],
            "missing_skills": [<list of skills>],
            "recommendation": "<recommendation for the candidate>"
            }}
        
        """