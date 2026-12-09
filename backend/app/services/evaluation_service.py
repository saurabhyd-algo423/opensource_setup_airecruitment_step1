"""Main evaluation service orchestrating technical and soft skills evaluation"""
import time
from typing import Dict, Any, Optional, Tuple
from datetime import datetime
from services.cosmos_service import (
    get_resume,
    get_jd,
    save_evaluation,
    set_resume_event_date_if_missing,
)
from services.blob_service import (
    get_file_from_interview_container,
    get_interview_transcript_timestamp,
)
from services.technical_evaluator import TechnicalEvaluator
from services.soft_skills_evaluator import SoftSkillsEvaluator
from services.data_transformer import DataTransformer
from models.evaluation_models import EvaluationReport, CandidateData, SkillScore


class EvaluationService:
    """Main service to orchestrate candidate evaluation"""
    
    def __init__(self):
        self.technical_evaluator = TechnicalEvaluator()
        self.soft_skills_evaluator = SoftSkillsEvaluator()
        self.transformer = DataTransformer()
    
    async def evaluate_candidate(self, resume_id: str) -> Tuple[bool, Optional[Dict], Optional[str]]:
        """
        Evaluate a candidate by ID
        
        Returns:
            Tuple of (success, evaluation_dict, error_message)
        """
        start_time = time.time()
        
        try:
            # 1. Fetch resume from Cosmos DB
            print(f"📋 Fetching resume: {resume_id}")
            resume = get_resume(resume_id)
            if not resume:
                return False, None, f"Resume not found: {resume_id}"
            
            # 2. Check if resume is in scheduled state
            if resume.get("state") != "scheduled":
                return False, None, f"Resume is in '{resume.get('state')}' state, not scheduled for interview"
            
            # 3. Get JD using jd_id from resume
            jd_id = resume.get("jd_id")
            if not jd_id:
                return False, None, f"No JD associated with resume {resume_id}"
            
            jd = get_jd(jd_id)
            if not jd:
                return False, None, f"Job description not found: {jd_id}"
            
            # 4. Get interview transcription from blob (CRITICAL - MUST EXIST)
            print(f"📄 Fetching transcription for resume: {resume_id}")
            transcription = self._get_transcription(resume_id)
            if not transcription:
                return False, None, f"Interview transcription not found for resume {resume_id}. Expected file: {resume_id}_transcription.txt in interview-files container"

            interview_taken_at = get_interview_transcript_timestamp(resume_id)
            if interview_taken_at:
                set_resume_event_date_if_missing(
                    resume_id,
                    "interview_taken_at",
                    interview_taken_at,
                )
            
            print(f"✅ Transcription found, length: {len(transcription)} characters")
            
            # 5. Get audio file if exists (optional - won't fail if missing)
            audio_bytes = self._get_audio_if_exists(resume_id)
            
            # 6. Transform resume and JD to text
            print("🔄 Transforming resume and JD to text")
            resume_text = self.transformer.transform_resume_to_text(resume)
            jd_text = self.transformer.transform_jd_to_text(jd)
            
            # 7. Extract candidate info
            candidate_info = self._extract_candidate_info(resume, jd)
            print(f"👤 Candidate: {candidate_info['name']} for role: {candidate_info['job_role']}")
            
            # 8. Run technical evaluation
            print("💻 Running technical evaluation...")
            technical_result = await self.technical_evaluator.evaluate(
                resume_text=resume_text,
                interview_transcript=transcription,
                job_description=jd_text,
                candidate_name=candidate_info["name"]
            )
            print(f"✅ Technical evaluation complete: {len(technical_result)} skills evaluated")
            
            # 9. Run soft skills evaluation
            print("🗣️ Running soft skills evaluation...")
            soft_skills_result = await self.soft_skills_evaluator.evaluate(
                interview_transcript=transcription,
                audio_bytes=audio_bytes,
                candidate_name=candidate_info["name"]
            )
            print(f"✅ Soft skills evaluation complete: {len(soft_skills_result)} skills evaluated")
            
            # 10. Calculate averages
            tech_avg = sum(s["score"] for s in technical_result) / len(technical_result) if technical_result else 0
            soft_avg = sum(s["score"] for s in soft_skills_result) / len(soft_skills_result) if soft_skills_result else 0
            overall_score = (tech_avg * 0.6 + soft_avg * 0.4) if tech_avg and soft_avg else 0

            # 11. Generate overall result with detailed summary
            overall_result = self._generate_overall_result(
                candidate_info["name"],
                candidate_info["job_role"],
                technical_result,
                soft_skills_result,
                transcription,
                resume_text
            )

            # 12. Generate qualitative analyses
            technical_qualitative = self._generate_technical_qualitative(
                candidate_info["name"],
                candidate_info["job_role"],
                technical_result,
                transcription,
                resume_text,
                jd_text
            )
            
            soft_skills_qualitative = self._generate_soft_skills_qualitative(
                candidate_info["name"],
                candidate_info["job_role"],
                soft_skills_result,
                transcription
            )
            
            # 13. Build evaluation report
            evaluation_report = EvaluationReport(
                candidateData=CandidateData(
                    id=resume_id,
                    name=candidate_info["name"],
                    email=candidate_info.get("email"),
                    location=candidate_info.get("location"),
                    jobRole=candidate_info["job_role"],
                    resumeUrl=None
                ),
                overallResult=overall_result,
                technicalSkills=[SkillScore(name=s["name"], score=s["score"]) for s in technical_result],
                softSkills=[SkillScore(name=s["name"], score=s["score"]) for s in soft_skills_result],
                technicalQualitative=technical_qualitative,
                softSkillsQualitative=soft_skills_qualitative,
                technical_average=round(tech_avg, 2),
                soft_skills_average=round(soft_avg, 2),
                overall_score=round(overall_score, 2),
                evaluation_date=datetime.now().isoformat()
            )
            
            # 14. Save evaluation to Cosmos DB
            evaluation_dict = evaluation_report.dict()
            update_success = save_evaluation(resume_id, evaluation_dict)

            if not update_success:
                return False, None, f"Failed to save evaluation to Cosmos DB for resume {resume_id}"

            processing_time = time.time() - start_time
            print(f"✨ Evaluation completed for {candidate_info['name']} in {processing_time:.2f}s")
            print(f"📊 Scores - Technical: {tech_avg:.1f}%, Soft Skills: {soft_avg:.1f}%, Overall: {overall_score:.1f}%")
            
            return True, evaluation_dict, None
            
        except Exception as e:
            print(f"❌ Evaluation failed for {resume_id}: {str(e)}")
            import traceback
            traceback.print_exc()
            return False, None, f"Evaluation failed: {str(e)}"
    
    def _get_transcription(self, resume_id: str) -> Optional[str]:
        """
        Get interview transcription from blob storage.
        Looks for files matching pattern: {resume_id}_transcription*.json
        Returns None if transcription not found.
        """
        try:
            # List all files in interview container
            from services.blob_service import list_interview_files
            all_files = list_interview_files()
            
            # Find files matching pattern: resume_id_transcription*.json
            matching_files = []
            pattern = f"{resume_id}_transcription"
            
            for filename in all_files:
                if filename.startswith(pattern) and filename.endswith('.json'):
                    matching_files.append(filename)
            
            if not matching_files:
                print(f"❌ Transcription NOT found for {resume_id}")
                return None
            
            matching_files.sort(reverse=True)
            blob_name = matching_files[0]
            
            print(f"Found transcription file: {blob_name}")
            
            # Read the JSON file
            transcription_bytes = get_file_from_interview_container(blob_name)
            if transcription_bytes:
                import json
                transcription_data = json.loads(transcription_bytes.decode('utf-8'))
                
                transcript_text = transcription_data.get('transcript') or transcription_data.get('text') or transcription_data.get('content')
                
                if not transcript_text:
                    transcript_text = json.dumps(transcription_data)
                
                print(f"Transcription loaded: {blob_name} ({len(transcript_text)} characters)")
                return transcript_text
            
            return None
            
        except Exception as e:
            print(f"Error reading transcription: {str(e)}")
            return None

    def _get_audio_if_exists(self, resume_id: str) -> Optional[bytes]:
        try:
            from services.blob_service import list_interview_files
            all_files = list_interview_files()
            
            # Find files matching pattern: resume_id_audio*
            pattern = f"{resume_id}_audio"
            
            matching_files = []
            for filename in all_files:
                if filename.startswith(pattern):
                    matching_files.append(filename)
            
            if not matching_files:
                print(f"🎵 No audio file found for {resume_id}")
                return None
            
            # Use the most recent file
            matching_files.sort(reverse=True)
            blob_name = matching_files[0]
            
            print(f"🎵 Found audio file: {blob_name}")
            return get_file_from_interview_container(blob_name)
            
        except Exception as e:
            print(f"Error checking audio file: {str(e)}")
            return None

    def _extract_candidate_info(self, resume: Dict, jd: Dict) -> Dict[str, Any]:
        """Extract candidate information from resume and JD"""
        metadata = resume.get("metadata", {})
        extracted_data = metadata.get("extracted_data", {})
        contact = extracted_data.get("contact", {})
        jd_metadata = jd.get("metadata", {})
        
        return {
            "name": contact.get("name") or extracted_data.get("candidate_name", "Unknown"),
            "email": contact.get("email"),
            "location": contact.get("location"),
            "job_role": jd_metadata.get("title", "Unknown Role")
        }
    

    def _generate_overall_result(self, candidate_name: str, job_role: str, 
                                technical_skills: list, soft_skills: list,
                                interview_transcript: str = "", resume_text: str = "") -> str:
        if not technical_skills or not soft_skills:
            return f"Evaluation incomplete for {candidate_name}. Missing technical or soft skills data."
        
        tech_avg = sum(s["score"] for s in technical_skills) / len(technical_skills)
        soft_avg = sum(s["score"] for s in soft_skills) / len(soft_skills)
        
        # Get top 3 technical skills
        top_technical = sorted(technical_skills, key=lambda x: x["score"], reverse=True)[:3]
        top_technical_text = ', '.join([f'{s["name"]} ({s["score"]})' for s in top_technical])
        
        # Get soft skills list
        soft_skills_text = ', '.join([f'{s["name"]} ({s["score"]})' for s in soft_skills])
        
        # Build prompt (matches POC)
        prompt = f"""You are an expert technical recruiter creating an executive summary of interview results.

    CANDIDATE: {candidate_name}
    POSITION: {job_role}
    AVERAGE TECHNICAL SCORE: {tech_avg:.1f}/100
    AVERAGE SOFT SKILLS SCORE: {soft_avg:.1f}/100

    TOP TECHNICAL SKILLS:
    {top_technical_text}

    SOFT SKILLS:
    {soft_skills_text}

    INTERVIEW HIGHLIGHTS:
    {interview_transcript[:500]}

    Write a compelling 2-3 sentence summary (max 200 words) about the candidate's interview performance for the {job_role} position. Be specific about strengths and fit for the role. Focus on hiring value and potential.

    Return ONLY the summary text, no JSON or additional formatting."""

        try:
            # Use the existing Azure OpenAI client
            from backend.app.services.ai_service import chat_client
            from config import AZURE_OPENAI_CHAT_DEPLOYMENT, TEMPERATURE, MAX_TOKENS
            
            response = chat_client.chat.completions.create(
                model=AZURE_OPENAI_CHAT_DEPLOYMENT,
                messages=[
                    {"role": "system", "content": "You are an expert technical recruiter."},
                    {"role": "user", "content": prompt}
                ],
                temperature=TEMPERATURE,
                max_tokens=MAX_TOKENS
            )
            
            result = response.choices[0].message.content.strip()
            print(f"📝 Generated overall summary for {candidate_name}")
            return result
            
        except Exception as e:
            print(f"Error generating overall summary: {str(e)}")
            # Fallback to template
            overall = (tech_avg * 0.6 + soft_avg * 0.4)
            if overall >= 85:
                rating = "Strong Hire"
            elif overall >= 70:
                rating = "Hire"
            elif overall >= 50:
                rating = "Consider with reservations"
            else:
                rating = "Do Not Hire"
            return f"Candidate {candidate_name} scored {tech_avg:.1f}% in technical skills and {soft_avg:.1f}% in soft skills. Overall recommendation: {rating} for the {job_role} position."

    def _generate_technical_qualitative(self, candidate_name: str, job_role: str,
                                        technical_skills: list, interview_transcript: str,
                                        resume_text: str, jd_text: str) -> str:
        """Generate technical qualitative analysis"""
        if not technical_skills:
            return f"Technical evaluation could not be completed for {candidate_name}."
        
        strengths = [s for s in technical_skills if s["score"] >= 70][:3]
        weaknesses = [s for s in technical_skills if s["score"] < 50][:2]
        
        lines = []
        
        if strengths:
            strength_names = [s["name"] for s in strengths]
            lines.append(f"{candidate_name} demonstrated strong proficiency in {', '.join(strength_names[:2])}.")
        
        if weaknesses:
            weakness_names = [s["name"] for s in weaknesses]
            lines.append(f"Areas for improvement include {', '.join(weakness_names)} where deeper understanding would be beneficial.")
        
        if not strengths and not weaknesses:
            lines.append(f"{candidate_name} showed basic technical competence for the {job_role} position.")
        
        lines.append(f"Overall technical assessment: {candidate_name} has the potential to succeed with appropriate technical guidance.")
        
        return " ".join(lines)
    
    def _generate_soft_skills_qualitative(self, candidate_name: str, job_role: str,
                                          soft_skills: list, interview_transcript: str) -> str:
        if not soft_skills:
            return f"Soft skills evaluation could not be completed for {candidate_name}."
        
        comm_score = next((s["score"] for s in soft_skills if s["name"] == "Communication"), 0)
        problem_score = next((s["score"] for s in soft_skills if s["name"] == "Problem Solving"), 0)
        leadership_score = next((s["score"] for s in soft_skills if s["name"] == "Leadership"), 0)
        
        lines = []
        
        if comm_score >= 70:
            lines.append(f"{candidate_name} communicates clearly and articulates thoughts effectively.")
        else:
            lines.append(f"{candidate_name}'s communication could be more structured and concise.")
        
        if problem_score >= 70:
            lines.append(f"Problem-solving approach shows analytical thinking and logical reasoning.")
        else:
            lines.append(f"Problem-solving skills would benefit from more structured approach.")
        
        if leadership_score >= 70:
            lines.append(f"Demonstrates leadership potential and takes initiative when appropriate.")
        
        if not lines:
            lines.append(f"{candidate_name} displays adequate interpersonal skills for the {job_role} role.")
        
        return " ".join(lines)


evaluation_service = EvaluationService()
