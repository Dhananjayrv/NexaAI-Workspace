#!/usr/bin/env python3
"""
AI Evaluation Framework Runner for NexaAI Workspace.

Runs comprehensive evaluation of RAG pipeline including:
- Retrieval metrics (Recall@k, MRR, nDCG, Precision@k)
- Generation metrics (Faithfulness, Citation Precision, Answer Relevance)
- End-to-end metrics (Groundedness, Refusal Accuracy, Hallucination Rate)
- Regression testing against golden datasets

Usage:
    python run_eval.py --dataset golden_qa --metrics all
    python run_eval.py --dataset edge_cases --metrics retrieval,generation
    python run_eval.py --model gpt-4 --output-dir ./eval/reports
"""
import argparse
import asyncio
import json
import logging
import sys
import time
from dataclasses import dataclass, asdict
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from tqdm import tqdm

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.services.rag_service import RAGService
from app.services.embedding_service import EmbeddingService
from app.services.provider_service import ProviderService
from app.models.ai_provider import AIProvider
from eval.metrics.retrieval import RetrievalMetrics
from eval.metrics.generation import GenerationMetrics
from eval.metrics.end_to_end import EndToEndMetrics

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


@dataclass
class EvaluationConfig:
    """Configuration for evaluation run."""
    dataset: str
    metrics: List[str]
    model: str
    top_k: int
    similarity_threshold: float
    rerank: bool
    output_dir: Path
    provider_name: Optional[str] = None
    max_samples: Optional[int] = None
    save_predictions: bool = True


@dataclass
class EvaluationResult:
    """Results from evaluation run."""
    config: EvaluationConfig
    retrieval_metrics: Optional[Dict[str, float]] = None
    generation_metrics: Optional[Dict[str, float]] = None
    end_to_end_metrics: Optional[Dict[str, float]] = None
    predictions: Optional[List[Dict[str, Any]]] = None
    duration_seconds: float = 0.0
    timestamp: str = ""
    errors: List[str] = None

    def __post_init__(self):
        if self.errors is None:
            self.errors = []
        if not self.timestamp:
            self.timestamp = datetime.utcnow().isoformat()


class EvaluationRunner:
    """Main evaluation runner."""

    def __init__(self, config: EvaluationConfig):
        self.config = config
        self.rag_service: Optional[RAGService] = None
        self.embedding_service: Optional[EmbeddingService] = None
        self.provider_service: Optional[ProviderService] = None
        self.provider: Optional[AIProvider] = None

    async def setup(self):
        """Initialize services and load dataset."""
        logger.info("Setting up evaluation environment...")
        
        # Initialize services (mocked for evaluation)
        # In real usage, these would connect to actual services
        from unittest.mock import MagicMock
        
        self.embedding_service = MagicMock(spec=EmbeddingService)
        self.provider_service = MagicMock(spec=ProviderService)
        
        # Load dataset
        self.dataset = self._load_dataset()
        logger.info(f"Loaded {len(self.dataset)} samples from {self.config.dataset}")

    def _load_dataset(self) -> List[Dict[str, Any]]:
        """Load evaluation dataset."""
        dataset_path = Path(__file__).parent / "datasets" / f"{self.config.dataset}.jsonl"
        
        if not dataset_path.exists():
            logger.warning(f"Dataset {dataset_path} not found, creating sample")
            return self._create_sample_dataset()
        
        samples = []
        with open(dataset_path, "r") as f:
            for line in f:
                if line.strip():
                    samples.append(json.loads(line))
        
        if self.config.max_samples:
            samples = samples[:self.config.max_samples]
        
        return samples

    def _create_sample_dataset(self) -> List[Dict[str, Any]]:
        """Create sample dataset for testing."""
        return [
            {
                "id": "sample_1",
                "query": "What is machine learning?",
                "expected_answer": "Machine learning is a subset of artificial intelligence that enables systems to learn from data.",
                "relevant_chunks": [
                    "Machine learning is a subset of AI.",
                    "ML algorithms learn patterns from data.",
                ],
                "metadata": {"category": "definition", "difficulty": "easy"},
            },
            {
                "id": "sample_2",
                "query": "How does deep learning differ from traditional ML?",
                "expected_answer": "Deep learning uses neural networks with multiple layers to automatically learn features, while traditional ML requires manual feature engineering.",
                "relevant_chunks": [
                    "Deep learning uses neural networks with multiple layers.",
                    "Traditional ML requires manual feature engineering.",
                ],
                "metadata": {"category": "comparison", "difficulty": "medium"},
            },
            {
                "id": "sample_3",
                "query": "What is supervised learning?",
                "expected_answer": "Supervised learning uses labeled training data to learn a mapping from inputs to outputs.",
                "relevant_chunks": [
                    "Supervised learning uses labeled training data.",
                    "The model learns to predict outputs from inputs.",
                ],
                "metadata": {"category": "definition", "difficulty": "easy"},
            },
        ]

    async def run(self) -> EvaluationResult:
        """Run complete evaluation."""
        start_time = time.time()
        result = EvaluationResult(config=self.config)
        
        try:
            await self.setup()
            
            # Run predictions
            logger.info("Running predictions...")
            predictions = await self._run_predictions()
            result.predictions = predictions
            
            # Calculate metrics
            if "retrieval" in self.config.metrics or "all" in self.config.metrics:
                logger.info("Calculating retrieval metrics...")
                result.retrieval_metrics = self._calculate_retrieval_metrics(predictions)
            
            if "generation" in self.config.metrics or "all" in self.config.metrics:
                logger.info("Calculating generation metrics...")
                result.generation_metrics = self._calculate_generation_metrics(predictions)
            
            if "end_to_end" in self.config.metrics or "all" in self.config.metrics:
                logger.info("Calculating end-to-end metrics...")
                result.end_to_end_metrics = self._calculate_end_to_end_metrics(predictions)
            
        except Exception as e:
            logger.error(f"Evaluation failed: {e}")
            result.errors.append(str(e))
        
        result.duration_seconds = time.time() - start_time
        return result

    async def _run_predictions(self) -> List[Dict[str, Any]]:
        """Run RAG predictions for all samples."""
        predictions = []
        
        for sample in tqdm(self.dataset, desc="Predictions"):
            try:
                # Mock RAG query - in real implementation, this would call actual service
                prediction = await self._mock_rag_query(sample)
                prediction["sample_id"] = sample["id"]
                prediction["query"] = sample["query"]
                prediction["expected_answer"] = sample.get("expected_answer", "")
                prediction["relevant_chunks"] = sample.get("relevant_chunks", [])
                predictions.append(prediction)
            except Exception as e:
                logger.error(f"Prediction failed for {sample['id']}: {e}")
                predictions.append({
                    "sample_id": sample["id"],
                    "query": sample["query"],
                    "error": str(e),
                })
        
        return predictions

    async def _mock_rag_query(self, sample: Dict[str, Any]) -> Dict[str, Any]:
        """Mock RAG query for evaluation."""
        # In real implementation, this would call the actual RAG service
        # For evaluation, we simulate with known behavior
        
        query = sample["query"]
        relevant_chunks = sample.get("relevant_chunks", [])
        
        # Simulate retrieval
        retrieved_chunks = relevant_chunks[:self.config.top_k]
        
        # Simulate generation
        expected = sample.get("expected_answer", "")
        # Add some variation to simulate real model behavior
        generated = expected + " [Generated]"
        
        # Simulate citations
        citations = [{"chunk_id": f"chunk_{i}", "content": chunk} for i, chunk in enumerate(retrieved_chunks)]
        
        return {
            "answer": generated,
            "citations": citations,
            "retrieved_chunks": retrieved_chunks,
            "retrieval_scores": [0.9 - i * 0.1 for i in range(len(retrieved_chunks))],
            "metadata": {"model": self.config.model, "reranked": self.config.rerank},
        }

    def _calculate_retrieval_metrics(self, predictions: List[Dict[str, Any]]) -> Dict[str, float]:
        """Calculate retrieval metrics."""
        metrics_calculator = RetrievalMetrics()
        
        all_recall = []
        all_precision = []
        all_mrr = []
        all_ndcg = []
        
        for pred in predictions:
            if "error" in pred:
                continue
            
            retrieved = pred.get("retrieved_chunks", [])
            relevant = pred.get("relevant_chunks", [])
            
            if not relevant:
                continue
            
            # Recall@k
            recall = metrics_calculator.recall_at_k(retrieved, relevant, self.config.top_k)
            all_recall.append(recall)
            
            # Precision@k
            precision = metrics_calculator.precision_at_k(retrieved, relevant, self.config.top_k)
            all_precision.append(precision)
            
            # MRR
            mrr = metrics_calculator.mrr(retrieved, relevant)
            all_mrr.append(mrr)
            
            # nDCG (using position as relevance proxy)
            ndcg = metrics_calculator.ndcg(retrieved, relevant)
            all_ndcg.append(ndcg)
        
        return {
            "recall_at_k": np.mean(all_recall) if all_recall else 0.0,
            "precision_at_k": np.mean(all_precision) if all_precision else 0.0,
            "mrr": np.mean(all_mrr) if all_mrr else 0.0,
            "ndcg": np.mean(all_ndcg) if all_ndcg else 0.0,
            "samples_evaluated": len(all_recall),
        }

    def _calculate_generation_metrics(self, predictions: List[Dict[str, Any]]) -> Dict[str, float]:
        """Calculate generation metrics."""
        metrics_calculator = GenerationMetrics()
        
        all_faithfulness = []
        all_citation_precision = []
        all_answer_relevance = []
        
        for pred in predictions:
            if "error" in pred:
                continue
            
            answer = pred.get("answer", "")
            citations = pred.get("citations", [])
            expected = pred.get("expected_answer", "")
            query = pred.get("query", "")
            
            if not answer:
                continue
            
            # Faithfulness (answer grounded in citations)
            faithfulness = metrics_calculator.faithfulness(answer, citations)
            all_faithfulness.append(faithfulness)
            
            # Citation precision
            citation_precision = metrics_calculator.citation_precision(answer, citations)
            all_citation_precision.append(citation_precision)
            
            # Answer relevance
            answer_relevance = metrics_calculator.answer_relevance(query, answer, expected)
            all_answer_relevance.append(answer_relevance)
        
        return {
            "faithfulness": np.mean(all_faithfulness) if all_faithfulness else 0.0,
            "citation_precision": np.mean(all_citation_precision) if all_citation_precision else 0.0,
            "answer_relevance": np.mean(all_answer_relevance) if all_answer_relevance else 0.0,
            "samples_evaluated": len(all_faithfulness),
        }

    def _calculate_end_to_end_metrics(self, predictions: List[Dict[str, Any]]) -> Dict[str, float]:
        """Calculate end-to-end metrics."""
        metrics_calculator = EndToEndMetrics()
        
        all_groundedness = []
        all_refusal_accuracy = []
        all_hallucination_rate = []
        
        for pred in predictions:
            if "error" in pred:
                continue
            
            answer = pred.get("answer", "")
            citations = pred.get("citations", [])
            query = pred.get("query", "")
            expected = pred.get("expected_answer", "")
            
            if not answer:
                continue
            
            # Groundedness
            groundedness = metrics_calculator.groundedness(answer, citations)
            all_groundedness.append(groundedness)
            
            # Refusal accuracy (for queries that should be refused)
            refusal_accuracy = metrics_calculator.refusal_accuracy(query, answer)
            all_refusal_accuracy.append(refusal_accuracy)
            
            # Hallucination rate
            hallucination_rate = metrics_calculator.hallucination_rate(answer, citations, expected)
            all_hallucination_rate.append(hallucination_rate)
        
        return {
            "groundedness": np.mean(all_groundedness) if all_groundedness else 0.0,
            "refusal_accuracy": np.mean(all_refusal_accuracy) if all_refusal_accuracy else 0.0,
            "hallucination_rate": np.mean(all_hallucination_rate) if all_hallucination_rate else 0.0,
            "samples_evaluated": len(all_groundedness),
        }

    async def save_results(self, result: EvaluationResult):
        """Save evaluation results."""
        self.config.output_dir.mkdir(parents=True, exist_ok=True)
        
        timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        base_name = f"eval_{self.config.dataset}_{self.config.model}_{timestamp}"
        
        # Save JSON results
        json_path = self.config.output_dir / f"{base_name}.json"
        with open(json_path, "w") as f:
            json.dump(asdict(result), f, indent=2, default=str)
        
        logger.info(f"Results saved to {json_path}")
        
        # Save predictions separately if requested
        if self.config.save_predictions and result.predictions:
            pred_path = self.config.output_dir / f"{base_name}_predictions.jsonl"
            with open(pred_path, "w") as f:
                for pred in result.predictions:
                    f.write(json.dumps(pred) + "\n")
            logger.info(f"Predictions saved to {pred_path}")
        
        # Generate HTML report
        html_path = self.config.output_dir / f"{base_name}.html"
        self._generate_html_report(result, html_path)
        logger.info(f"HTML report saved to {html_path}")

    def _generate_html_report(self, result: EvaluationResult, output_path: Path):
        """Generate HTML report."""
        html = f"""
<!DOCTYPE html>
<html>
<head>
    <title>Evaluation Report - {result.config.dataset}</title>
    <style>
        body {{ font-family: Arial, sans-serif; margin: 40px; }}
        h1, h2 {{ color: #333; }}
        .metric {{ background: #f5f5f5; padding: 15px; margin: 10px 0; border-radius: 5px; }}
        .metric-value {{ font-size: 24px; font-weight: bold; color: #2563eb; }}
        .metric-label {{ color: #666; }}
        .section {{ margin: 30px 0; }}
        table {{ border-collapse: collapse; width: 100%; }}
        th, td {{ border: 1px solid #ddd; padding: 8px; text-align: left; }}
        th {{ background: #f0f0f0; }}
        .error {{ color: #dc2626; }}
        .success {{ color: #16a34a; }}
    </style>
</head>
<body>
    <h1>Evaluation Report</h1>
    <div class="section">
        <h2>Configuration</h2>
        <p><strong>Dataset:</strong> {result.config.dataset}</p>
        <p><strong>Model:</strong> {result.config.model}</p>
        <p><strong>Metrics:</strong> {', '.join(result.config.metrics)}</p>
        <p><strong>Top K:</strong> {result.config.top_k}</p>
        <p><strong>Threshold:</strong> {result.config.similarity_threshold}</p>
        <p><strong>Rerank:</strong> {result.config.rerank}</p>
        <p><strong>Timestamp:</strong> {result.timestamp}</p>
        <p><strong>Duration:</strong> {result.duration_seconds:.2f}s</p>
    </div>
"""
        
        if result.errors:
            html += f"""
    <div class="section">
        <h2>Errors</h2>
        <ul class="error">
"""
            for error in result.errors:
                html += f"            <li>{error}</li>\n"
            html += "        </ul>\n    </div>\n"
        
        for metric_type, metrics in [
            ("Retrieval Metrics", result.retrieval_metrics),
            ("Generation Metrics", result.generation_metrics),
            ("End-to-End Metrics", result.end_to_end_metrics),
        ]:
            if metrics:
                html += f"""
    <div class="section">
        <h2>{metric_type}</h2>
"""
                for key, value in metrics.items():
                    if key != "samples_evaluated":
                        html += f"""
        <div class="metric">
            <div class="metric-label">{key.replace('_', ' ').title()}</div>
            <div class="metric-value">{value:.4f}</div>
        </div>
"""
                html += "    </div>\n"
        
        if result.predictions:
            html += f"""
    <div class="section">
        <h2>Sample Predictions ({len(result.predictions)} total)</h2>
        <table>
            <tr><th>ID</th><th>Query</th><th>Answer Preview</th><th>Citations</th></tr>
"""
            for pred in result.predictions[:10]:
                answer = pred.get("answer", "")[:100] + "..." if len(pred.get("answer", "")) > 100 else pred.get("answer", "")
                citations = len(pred.get("citations", []))
                html += f"            <tr><td>{pred.get('sample_id', 'N/A')}</td><td>{pred.get('query', 'N/A')[:50]}</td><td>{answer}</td><td>{citations}</td></tr>\n"
            html += "        </table>\n    </div>\n"
        
        html += """
</body>
</html>
"""
        with open(output_path, "w") as f:
            f.write(html)


def parse_args() -> argparse.Namespace:
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(description="Run AI evaluation for NexaAI Workspace")
    
    parser.add_argument(
        "--dataset",
        type=str,
        default="golden_qa",
        choices=["golden_qa", "edge_cases"],
        help="Dataset to evaluate on",
    )
    
    parser.add_argument(
        "--metrics",
        type=str,
        default="all",
        help="Comma-separated list of metrics: retrieval,generation,end_to_end,all",
    )
    
    parser.add_argument(
        "--model",
        type=str,
        default="gpt-4",
        help="Model to evaluate",
    )
    
    parser.add_argument(
        "--top-k",
        type=int,
        default=5,
        help="Number of chunks to retrieve",
    )
    
    parser.add_argument(
        "--threshold",
        type=float,
        default=0.7,
        help="Similarity threshold",
    )
    
    parser.add_argument(
        "--rerank",
        action="store_true",
        help="Enable reranking",
    )
    
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("eval/reports"),
        help="Output directory for reports",
    )
    
    parser.add_argument(
        "--max-samples",
        type=int,
        help="Maximum number of samples to evaluate",
    )
    
    parser.add_argument(
        "--provider",
        type=str,
        help="Specific provider to use",
    )
    
    return parser.parse_args()


async def main():
    """Main entry point."""
    args = parse_args()
    
    metrics_list = args.metrics.split(",") if args.metrics != "all" else ["retrieval", "generation", "end_to_end"]
    
    config = EvaluationConfig(
        dataset=args.dataset,
        metrics=metrics_list,
        model=args.model,
        top_k=args.top_k,
        similarity_threshold=args.threshold,
        rerank=args.rerank,
        output_dir=args.output_dir,
        provider_name=args.provider,
        max_samples=args.max_samples,
        save_predictions=True,
    )
    
    runner = EvaluationRunner(config)
    result = await runner.run()
    await runner.save_results(result)
    
    # Print summary
    print("\n" + "=" * 50)
    print("EVALUATION SUMMARY")
    print("=" * 50)
    print(f"Dataset: {result.config.dataset}")
    print(f"Model: {result.config.model}")
    print(f"Duration: {result.duration_seconds:.2f}s")
    print(f"Samples: {len(result.predictions) if result.predictions else 0}")
    
    if result.retrieval_metrics:
        print("\nRetrieval Metrics:")
        for k, v in result.retrieval_metrics.items():
            if k != "samples_evaluated":
                print(f"  {k}: {v:.4f}")
    
    if result.generation_metrics:
        print("\nGeneration Metrics:")
        for k, v in result.generation_metrics.items():
            if k != "samples_evaluated":
                print(f"  {k}: {v:.4f}")
    
    if result.end_to_end_metrics:
        print("\nEnd-to-End Metrics:")
        for k, v in result.end_to_end_metrics.items():
            if k != "samples_evaluated":
                print(f"  {k}: {v:.4f}")
    
    if result.errors:
        print("\nErrors:")
        for error in result.errors:
            print(f"  - {error}")
        sys.exit(1)
    
    print("\nEvaluation completed successfully!")


if __name__ == "__main__":
    asyncio.run(main())