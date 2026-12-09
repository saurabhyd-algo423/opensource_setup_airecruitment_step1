"""Technical evaluation service using Azure OpenAI"""
import json
import logging
from typing import List, Dict, Any
from openai import AzureOpenAI
from config import (
    AZURE_OPENAI_CHAT_ENDPOINT,
    AZURE_OPENAI_CHAT_KEY,
    AZURE_OPENAI_CHAT_DEPLOYMENT,
    AZURE_OPENAI_CHAT_API_VERSION,
    TEMPERATURE,
    MAX_TOKENS
)

logger = logging.getLogger(__name__)

# Fixed technical skills to evaluate
TECHNICAL_SKILLS = [
    "Programming Languages",
    "System Design",
    "Database Knowledge",
    "Cloud Platforms",
    "DevOps Practices",
    "API Development",
    "Testing Methodologies",
    "Code Quality",
    "Problem Solving",
    "Architecture Understanding"
]


class TechnicalEvaluator:
    """Evaluates technical skills from resume and interview transcript"""
    
    def __init__(self):
        self.client = AzureOpenAI(
            api_key=AZURE_OPENAI_CHAT_KEY,
            api_version=AZURE_OPENAI_CHAT_API_VERSION,
            azure_endpoint=AZURE_OPENAI_CHAT_ENDPOINT
        )
        self.deployment = AZURE_OPENAI_CHAT_DEPLOYMENT
    
    async def evaluate(self, resume_text: str, interview_transcript: str, 
                       job_description: str, candidate_name: str) -> List[Dict[str, Any]]:
        """
        Evaluate technical skills and return list of skills with scores
        """
        prompt = self._build_prompt(resume_text, interview_transcript, job_description, candidate_name)
        
        try:
            response = self.client.chat.completions.create(
                model=self.deployment,
                messages=[
                    {"role": "system", "content": "You are an expert technical interviewer. Return strictly valid JSON."},
                    {"role": "user", "content": prompt}
                ],
                temperature=TEMPERATURE,
                max_tokens=MAX_TOKENS,
                response_format={"type": "json_object"}
            )
            
            content = response.choices[0].message.content
            result = self._parse_response(content)
            
            logger.info(f"Technical evaluation completed for {candidate_name}")
            return result
            
        except Exception as e:
            logger.error(f"Error in technical evaluation: {str(e)}")
            # Return default scores if evaluation fails
            return [{"name": skill, "score": 50} for skill in TECHNICAL_SKILLS[:8]]
    
    def _build_prompt(self, resume_text: str, interview_transcript: str, 
                      job_description: str, candidate_name: str) -> str:
        """Build evaluation prompt"""
        return f"""You are an expert technical interviewer evaluating candidate {candidate_name}.

JOB DESCRIPTION:
{job_description[:2000]}

CANDIDATE RESUME:
{resume_text[:2000]}

INTERVIEW TRANSCRIPT:
{interview_transcript[:2000]}

Evaluate the candidate on these technical skills (score 0-100):
1. Programming Languages (proficiency in required languages)
2. System Design (architecture, scalability patterns)
3. Database Knowledge (SQL, NoSQL, optimization)
4. Cloud Platforms (AWS, Azure, GCP)
5. DevOps Practices (CI/CD, monitoring, automation)
6. API Development (REST, GraphQL, microservices)
7. Testing Methodologies (unit, integration, e2e)
8. Code Quality (clean code, patterns, best practices)
9. Problem Solving (algorithmic thinking, debugging)
10. Architecture Understanding (design patterns, trade-offs)

Return ONLY valid JSON with this format:
{{
    "skills": [
        {{"name": "Programming Languages", "score": 85}},
        {{"name": "System Design", "score": 75}},
        ...
    ]
}}

Scores must be based on evidence from resume and interview. Be specific in evaluation."""
    
    def _parse_response(self, content: str) -> List[Dict[str, Any]]:
        """Parse JSON response"""
        try:
            if content.startswith("```"):
                content = content.split("```")[1]
                if content.startswith("json"):
                    content = content[4:]
            content = content.strip()
            
            data = json.loads(content)
            return data.get("skills", [])
        except Exception as e:
            logger.error(f"Error parsing technical evaluation response: {str(e)}")
            return [{"name": skill, "score": 50} for skill in TECHNICAL_SKILLS[:8]]
