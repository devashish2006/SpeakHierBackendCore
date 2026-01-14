"""
Example usage script demonstrating the SpeakHier platform.

This script shows how to:
1. Upload a resume
2. Start an interview
3. Submit answers
4. Complete and get final score
"""

import asyncio
import json
from pathlib import Path

import httpx


class SpeakHierClient:
    """Simple client for interacting with SpeakHier API."""

    def __init__(self, base_url: str = "http://localhost:8000"):
        self.base_url = base_url
        self.session_id = None

    async def upload_resume(self, resume_path: str, candidate_id: str = None):
        """Upload a resume file."""
        async with httpx.AsyncClient(timeout=60.0) as client:
            with open(resume_path, "rb") as f:
                files = {"file": (Path(resume_path).name, f, "application/pdf")}
                data = {}
                if candidate_id:
                    data["candidate_id"] = candidate_id

                response = await client.post(
                    f"{self.base_url}/api/v1/resume/upload",
                    files=files,
                    data=data,
                )

            response.raise_for_status()
            result = response.json()
            self.session_id = result["session_id"]

            print("✅ Resume uploaded successfully!")
            print(f"   Session ID: {self.session_id}")
            print(f"   Skills extracted: {result['stats']['skills_extracted']}")
            print(f"   Experience entries: {result['stats']['experience_entries']}")
            print(f"   Vector chunks: {result['stats']['vector_chunks_stored']}")

            return result

    async def start_interview(self):
        """Start the interview."""
        if not self.session_id:
            raise ValueError("Upload resume first")

        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(
                f"{self.base_url}/api/v1/interview/start",
                json={"session_id": self.session_id, "interview_type": "standard"},
            )

        response.raise_for_status()
        result = response.json()

        print("\n🎤 Interview started!")
        print(f"\n❓ Question {result['turn_number']}:")
        print(f"   {result['question']['question_text']}")
        print(f"   (Category: {result['question']['category']}, "
              f"Difficulty: {result['question']['difficulty']})")

        return result

    async def submit_answer(self, question_id: str, answer_text: str):
        """Submit an answer and get next question."""
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(
                f"{self.base_url}/api/v1/interview/answer",
                json={
                    "session_id": self.session_id,
                    "question_id": question_id,
                    "answer_text": answer_text,
                },
            )

        response.raise_for_status()
        result = response.json()

        if result["interview_complete"]:
            print("\n✅ Interview completed!")
        else:
            print(f"\n❓ Question {result['turn_number']}:")
            print(f"   {result['question']['question_text']}")
            print(f"   (Category: {result['question']['category']}, "
                  f"Difficulty: {result['question']['difficulty']})")

        return result

    async def complete_interview(self):
        """Complete interview and get final score."""
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(
                f"{self.base_url}/api/v1/interview/complete",
                params={"session_id": self.session_id},
            )

        response.raise_for_status()
        result = response.json()

        print("\n" + "=" * 70)
        print("📊 FINAL SCORE")
        print("=" * 70)

        score = result["final_score"]

        print(f"\n🎯 Recommendation: {score['recommendation']}")
        print(f"🏆 Final Score: {score['final_score']:.1f}/100")
        print(f"🔒 Confidence: {score['confidence']:.0%}")

        print("\n📈 Dimension Breakdown:")
        print(f"   Technical:      {score['technical']['overall']:.1f}/100")
        print(f"   Behavioral:     {score['behavioral']['overall']:.1f}/100")
        print(f"   Communication:  {score['communication']['overall']:.1f}/100")

        if score["strengths"]:
            print("\n💪 Strengths:")
            for strength in score["strengths"]:
                print(f"   • {strength}")

        if score["areas_of_concern"]:
            print("\n⚠️  Areas of Concern:")
            for concern in score["areas_of_concern"]:
                print(f"   • {concern}")

        print("\n📝 Reasoning:")
        for reason in score["reasoning"]:
            print(f"   • {reason}")

        print("=" * 70)

        return result


async def main():
    """Example workflow."""
    print("🚀 SpeakHier Demo - AI Interview Platform\n")

    client = SpeakHierClient()

    # Example: Upload resume
    print("📄 Step 1: Uploading resume...")
    # NOTE: Replace with actual resume file path
    # await client.upload_resume("path/to/resume.pdf", candidate_id="DEMO_001")

    # For demo, we'll simulate with a session ID
    # In real usage, you'd get this from upload_resume()
    print("   (Skipping upload for demo - use actual resume file)\n")

    # Example: Start interview
    print("📄 Step 2: Starting interview...")
    # result = await client.start_interview()

    # Example: Answer questions
    print("\n📄 Step 3: Answering questions...")
    print("   (In real usage, you'd answer 10-15 questions)\n")

    # Example answers (in real usage, these would come from candidate)
    # sample_answer = "In our microservices architecture, I implemented service discovery using Consul..."
    # result = await client.submit_answer(
    #     question_id=result["question"]["question_id"],
    #     answer_text=sample_answer
    # )

    # ... continue answering until interview_complete is True

    # Example: Get final score
    print("📄 Step 4: Getting final score...")
    # await client.complete_interview()

    print("\n✨ Demo complete!")
    print("\nTo use this script:")
    print("1. Ensure API is running (python app/main.py)")
    print("2. Uncomment the API calls in this script")
    print("3. Replace 'path/to/resume.pdf' with actual resume")
    print("4. Run: python examples/demo_usage.py")


if __name__ == "__main__":
    asyncio.run(main())
