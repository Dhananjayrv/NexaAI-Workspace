"""
Generation evaluation metrics for RAG systems.

Implements:
- Faithfulness (LLM-as-judge)
- Citation Precision
- Answer Relevance
- Fluency
- Consistency
"""
import re
from typing import List, Dict, Any, Optional
import numpy as np


class GenerationMetrics:
    """Metrics for evaluating generation quality."""

    def faithfulness(
        self,
        answer: str,
        citations: List[Dict[str, Any]],
        context: Optional[List[str]] = None,
    ) -> float:
        """
        Calculate faithfulness score (answer grounded in citations).
        
        Uses simple heuristic: checks if answer claims are supported by citations.
        In production, would use LLM-as-judge for more accurate evaluation.
        
        Args:
            answer: Generated answer text
            citations: List of citation dicts with 'content' key
            context: Optional full context passages
            
        Returns:
            Faithfulness score in [0, 1]
        """
        if not answer.strip():
            return 0.0
        
        if not citations:
            return 0.0
        
        # Extract citation texts
        citation_texts = []
        for c in citations:
            if isinstance(c, dict):
                citation_texts.append(c.get("content", ""))
            else:
                citation_texts.append(str(c))
        
        combined_context = " ".join(citation_texts)
        if context:
            combined_context += " " + " ".join(context)
        
        # Simple approach: check overlap of key terms
        answer_sentences = self._split_sentences(answer)
        if not answer_sentences:
            return 0.0
        
        supported_count = 0
        for sentence in answer_sentences:
            if self._is_supported(sentence, combined_context):
                supported_count += 1
        
        return supported_count / len(answer_sentences)

    def citation_precision(
        self,
        answer: str,
        citations: List[Dict[str, Any]],
    ) -> float:
        """
        Calculate citation precision (cited sources actually support answer).
        
        Args:
            answer: Generated answer text
            citations: List of citation dicts
            
        Returns:
            Citation precision in [0, 1]
        """
        if not citations:
            return 0.0
        
        answer_sentences = self._split_sentences(answer)
        if not answer_sentences:
            return 0.0
        
        supported_citations = 0
        for citation in citations:
            citation_text = citation.get("content", "") if isinstance(citation, dict) else str(citation)
            
            # Check if this citation supports any sentence in answer
            for sentence in answer_sentences:
                if self._is_supported(sentence, citation_text):
                    supported_citations += 1
                    break
        
        return supported_citations / len(citations)

    def answer_relevance(
        self,
        query: str,
        answer: str,
        expected_answer: Optional[str] = None,
    ) -> float:
        """
        Calculate answer relevance to query.
        
        Args:
            query: User query
            answer: Generated answer
            expected_answer: Optional ground truth answer
            
        Returns:
            Relevance score in [0, 1]
        """
        if not answer.strip() or not query.strip():
            return 0.0
        
        # Extract key terms from query
        query_terms = self._extract_key_terms(query)
        answer_terms = self._extract_key_terms(answer)
        
        if not query_terms:
            return 0.5  # Neutral if query has no key terms
        
        # Term overlap
        overlap = len(query_terms & answer_terms) / len(query_terms)
        
        # If expected answer provided, also check similarity
        if expected_answer:
            expected_terms = self._extract_key_terms(expected_answer)
            if expected_terms:
                expected_overlap = len(expected_terms & answer_terms) / len(expected_terms)
                # Combine with query overlap
                overlap = (overlap + expected_overlap) / 2
        
        return min(overlap, 1.0)

    def fluency(self, answer: str) -> float:
        """
        Calculate fluency score (basic heuristic).
        
        Args:
            answer: Generated answer text
            
        Returns:
            Fluency score in [0, 1]
        """
        if not answer.strip():
            return 0.0
        
        # Check for basic fluency indicators
        sentences = self._split_sentences(answer)
        if not sentences:
            return 0.0
        
        # Penalize very short or very long sentences
        avg_length = np.mean([len(s.split()) for s in sentences])
        length_score = 1.0 - min(abs(avg_length - 20) / 50, 1.0)
        
        # Check for repetition
        words = answer.lower().split()
        if len(words) > 10:
            unique_ratio = len(set(words)) / len(words)
            repetition_score = unique_ratio
        else:
            repetition_score = 1.0
        
        # Check for incomplete sentences (ending without punctuation)
        incomplete = sum(1 for s in sentences if not s.rstrip()[-1] in ".!?")
        completeness_score = 1.0 - (incomplete / len(sentences))
        
        return np.mean([length_score, repetition_score, completeness_score])

    def consistency(
        self,
        answer: str,
        citations: List[Dict[str, Any]],
    ) -> float:
        """
        Calculate internal consistency (answer doesn't contradict citations).
        
        Args:
            answer: Generated answer text
            citations: List of citation dicts
            
        Returns:
            Consistency score in [0, 1]
        """
        if not answer.strip() or not citations:
            return 1.0  # Neutral if no citations to contradict
        
        # Extract factual claims from answer (simplified)
        claims = self._extract_claims(answer)
        if not claims:
            return 1.0
        
        citation_texts = []
        for c in citations:
            if isinstance(c, dict):
                citation_texts.append(c.get("content", ""))
            else:
                citation_texts.append(str(c))
        
        combined_citations = " ".join(citation_texts)
        
        # Check each claim against citations
        consistent_count = 0
        for claim in claims:
            if self._is_supported(claim, combined_citations):
                consistent_count += 1
        
        return consistent_count / len(claims) if claims else 1.0

    def _split_sentences(self, text: str) -> List[str]:
        """Split text into sentences."""
        # Simple sentence splitting
        sentences = re.split(r'[.!?]+', text)
        return [s.strip() for s in sentences if s.strip()]

    def _extract_key_terms(self, text: str) -> set:
        """Extract key terms from text."""
        # Remove stop words and extract meaningful terms
        stop_words = {
            "the", "a", "an", "and", "or", "but", "in", "on", "at", "to", "for",
            "of", "with", "by", "from", "is", "are", "was", "were", "be", "been",
            "being", "have", "has", "had", "do", "does", "did", "will", "would",
            "could", "should", "may", "might", "must", "can", "this", "that",
            "these", "those", "what", "which", "who", "whom", "whose", "where",
            "when", "why", "how", "i", "you", "he", "she", "it", "we", "they",
        }
        
        words = re.findall(r'\b\w+\b', text.lower())
        return {w for w in words if w not in stop_words and len(w) > 2}

    def _is_supported(self, claim: str, context: str) -> bool:
        """
        Check if a claim is supported by context.
        
        Simple heuristic: significant term overlap.
        """
        claim_terms = self._extract_key_terms(claim)
        context_terms = self._extract_key_terms(context)
        
        if not claim_terms:
            return True
        
        overlap = len(claim_terms & context_terms) / len(claim_terms)
        return overlap > 0.3  # Threshold for support

    def _extract_claims(self, text: str) -> List[str]:
        """Extract factual claims from text."""
        # Simple approach: treat each sentence as a claim
        return self._split_sentences(text)


class GenerationEvaluator:
    """High-level generation evaluator."""

    def __init__(self):
        self.metrics = GenerationMetrics()

    def evaluate(
        self,
        samples: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """
        Evaluate generation for multiple samples.
        
        Args:
            samples: List of dicts with 'answer', 'citations', 'query', 'expected_answer'
            
        Returns:
            Dict with aggregated metrics
        """
        results = {
            "per_sample": [],
            "aggregate": {},
        }
        
        all_faithfulness = []
        all_citation_precision = []
        all_answer_relevance = []
        all_fluency = []
        all_consistency = []
        
        for sample in samples:
            answer = sample.get("answer", "")
            citations = sample.get("citations", [])
            query = sample.get("query", "")
            expected = sample.get("expected_answer", "")
            context = sample.get("context", None)
            
            if not answer:
                continue
            
            faithfulness = self.metrics.faithfulness(answer, citations, context)
            citation_precision = self.metrics.citation_precision(answer, citations)
            answer_relevance = self.metrics.answer_relevance(query, answer, expected)
            fluency = self.metrics.fluency(answer)
            consistency = self.metrics.consistency(answer, citations)
            
            all_faithfulness.append(faithfulness)
            all_citation_precision.append(citation_precision)
            all_answer_relevance.append(answer_relevance)
            all_fluency.append(fluency)
            all_consistency.append(consistency)
            
            results["per_sample"].append({
                "sample_id": sample.get("id", ""),
                "faithfulness": faithfulness,
                "citation_precision": citation_precision,
                "answer_relevance": answer_relevance,
                "fluency": fluency,
                "consistency": consistency,
            })
        
        results["aggregate"] = {
            "faithfulness": np.mean(all_faithfulness) if all_faithfulness else 0.0,
            "citation_precision": np.mean(all_citation_precision) if all_citation_precision else 0.0,
            "answer_relevance": np.mean(all_answer_relevance) if all_answer_relevance else 0.0,
            "fluency": np.mean(all_fluency) if all_fluency else 0.0,
            "consistency": np.mean(all_consistency) if all_consistency else 0.0,
            "num_samples": len(all_faithfulness),
        }
        
        return results


# Example usage
if __name__ == "__main__":
    evaluator = GenerationEvaluator()
    
    samples = [
        {
            "id": "1",
            "query": "What is machine learning?",
            "answer": "Machine learning is a subset of AI that learns from data. It includes supervised and unsupervised learning.",
            "citations": [
                {"content": "Machine learning is a subset of artificial intelligence."},
                {"content": "Supervised learning uses labeled data."},
                {"content": "Unsupervised learning finds patterns in unlabeled data."},
            ],
            "expected_answer": "Machine learning is a subset of AI that enables systems to learn from data.",
        },
        {
            "id": "2",
            "query": "What is deep learning?",
            "answer": "Deep learning uses neural networks with many layers to learn complex patterns.",
            "citations": [
                {"content": "Deep learning is a subset of machine learning."},
                {"content": "Neural networks have multiple hidden layers."},
            ],
            "expected_answer": "Deep learning uses multi-layer neural networks.",
        },
    ]
    
    results = evaluator.evaluate(samples)
    
    print("Generation Evaluation Results:")
    print("=" * 50)
    for metric, value in results["aggregate"].items():
        if metric != "num_samples":
            print(f"{metric}: {value:.4f}")
    print(f"Samples evaluated: {results['aggregate']['num_samples']}")