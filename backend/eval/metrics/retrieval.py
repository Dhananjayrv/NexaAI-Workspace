"""
Retrieval evaluation metrics for RAG systems.

Implements:
- Recall@k
- Precision@k
- Mean Reciprocal Rank (MRR)
- Normalized Discounted Cumulative Gain (nDCG)
- Mean Average Precision (MAP)
"""
from typing import List, Set, Dict, Any
import numpy as np


class RetrievalMetrics:
    """Metrics for evaluating retrieval quality."""

    def recall_at_k(self, retrieved: List[str], relevant: List[str], k: int) -> float:
        """
        Calculate Recall@k.
        
        Recall@k = |retrieved[:k] ∩ relevant| / |relevant|
        
        Args:
            retrieved: List of retrieved chunk IDs (ordered by relevance)
            relevant: List of relevant chunk IDs
            k: Number of top results to consider
            
        Returns:
            Recall@k score in [0, 1]
        """
        if not relevant:
            return 1.0
        
        retrieved_k = set(retrieved[:k])
        relevant_set = set(relevant)
        
        return len(retrieved_k & relevant_set) / len(relevant_set)

    def precision_at_k(self, retrieved: List[str], relevant: List[str], k: int) -> float:
        """
        Calculate Precision@k.
        
        Precision@k = |retrieved[:k] ∩ relevant| / k
        
        Args:
            retrieved: List of retrieved chunk IDs (ordered by relevance)
            relevant: List of relevant chunk IDs
            k: Number of top results to consider
            
        Returns:
            Precision@k score in [0, 1]
        """
        if k == 0:
            return 0.0
        
        retrieved_k = set(retrieved[:k])
        relevant_set = set(relevant)
        
        return len(retrieved_k & relevant_set) / k

    def mrr(self, retrieved: List[str], relevant: List[str]) -> float:
        """
        Calculate Mean Reciprocal Rank (MRR).
        
        MRR = 1 / rank_of_first_relevant_document
        
        Args:
            retrieved: List of retrieved chunk IDs (ordered by relevance)
            relevant: List of relevant chunk IDs
            
        Returns:
            MRR score in [0, 1]
        """
        relevant_set = set(relevant)
        
        for rank, chunk_id in enumerate(retrieved, 1):
            if chunk_id in relevant_set:
                return 1.0 / rank
        
        return 0.0

    def ndcg(self, retrieved: List[str], relevant: List[str], k: int = None) -> float:
        """
        Calculate Normalized Discounted Cumulative Gain (nDCG).
        
        nDCG = DCG / IDCG
        
        Args:
            retrieved: List of retrieved chunk IDs (ordered by relevance)
            relevant: List of relevant chunk IDs
            k: Cutoff rank (default: len(retrieved))
            
        Returns:
            nDCG score in [0, 1]
        """
        if k is None:
            k = len(retrieved)
        
        retrieved_k = retrieved[:k]
        relevant_set = set(relevant)
        
        # Calculate DCG
        dcg = 0.0
        for i, chunk_id in enumerate(retrieved_k):
            relevance = 1.0 if chunk_id in relevant_set else 0.0
            dcg += relevance / np.log2(i + 2)  # i+2 because log2(1) = 0
        
        # Calculate IDCG (ideal DCG)
        ideal_relevance = [1.0] * min(len(relevant), k)
        idcg = sum(rel / np.log2(i + 2) for i, rel in enumerate(ideal_relevance))
        
        if idcg == 0:
            return 1.0 if dcg == 0 else 0.0
        
        return dcg / idcg

    def average_precision(self, retrieved: List[str], relevant: List[str]) -> float:
        """
        Calculate Average Precision (AP).
        
        AP = sum(Precision@k * rel(k)) / |relevant|
        
        Args:
            retrieved: List of retrieved chunk IDs (ordered by relevance)
            relevant: List of relevant chunk IDs
            
        Returns:
            AP score in [0, 1]
        """
        if not relevant:
            return 1.0
        
        relevant_set = set(relevant)
        precisions = []
        
        for i, chunk_id in enumerate(retrieved):
            if chunk_id in relevant_set:
                precision = len(set(retrieved[:i+1]) & relevant_set) / (i + 1)
                precisions.append(precision)
        
        if not precisions:
            return 0.0
        
        return sum(precisions) / len(relevant)

    def map(self, queries_results: List[Tuple[List[str], List[str]]]) -> float:
        """
        Calculate Mean Average Precision (MAP).
        
        Args:
            queries_results: List of (retrieved, relevant) tuples for each query
            
        Returns:
            MAP score in [0, 1]
        """
        if not queries_results:
            return 0.0
        
        aps = [self.average_precision(retrieved, relevant) for retrieved, relevant in queries_results]
        return np.mean(aps)

    def hit_rate(self, retrieved: List[str], relevant: List[str], k: int) -> float:
        """
        Calculate Hit Rate@k (whether any relevant document is in top-k).
        
        Args:
            retrieved: List of retrieved chunk IDs
            relevant: List of relevant chunk IDs
            k: Cutoff rank
            
        Returns:
            1.0 if any relevant in top-k, else 0.0
        """
        retrieved_k = set(retrieved[:k])
        relevant_set = set(relevant)
        
        return 1.0 if retrieved_k & relevant_set else 0.0

    def reciprocal_rank(self, retrieved: List[str], relevant: List[str]) -> float:
        """
        Calculate Reciprocal Rank (same as MRR for single query).
        
        Args:
            retrieved: List of retrieved chunk IDs
            relevant: List of relevant chunk IDs
            
        Returns:
            Reciprocal rank score
        """
        return self.mrr(retrieved, relevant)

    def f1_at_k(self, retrieved: List[str], relevant: List[str], k: int) -> float:
        """
        Calculate F1@k (harmonic mean of Precision@k and Recall@k).
        
        Args:
            retrieved: List of retrieved chunk IDs
            relevant: List of relevant chunk IDs
            k: Cutoff rank
            
        Returns:
            F1@k score in [0, 1]
        """
        precision = self.precision_at_k(retrieved, relevant, k)
        recall = self.recall_at_k(retrieved, relevant, k)
        
        if precision + recall == 0:
            return 0.0
        
        return 2 * precision * recall / (precision + recall)


class RetrievalEvaluator:
    """High-level retrieval evaluator for batch evaluation."""

    def __init__(self):
        self.metrics = RetrievalMetrics()

    def evaluate(
        self,
        queries_results: List[Dict[str, Any]],
        k_values: List[int] = None,
    ) -> Dict[str, Any]:
        """
        Evaluate retrieval for multiple queries.
        
        Args:
            queries_results: List of dicts with 'retrieved' and 'relevant' keys
            k_values: List of k values to evaluate
            
        Returns:
            Dict with aggregated metrics
        """
        if k_values is None:
            k_values = [1, 3, 5, 10]
        
        results = {
            "per_query": [],
            "aggregate": {},
        }
        
        all_recall = {k: [] for k in k_values}
        all_precision = {k: [] for k in k_values}
        all_mrr = []
        all_ndcg = {k: [] for k in k_values}
        all_hit_rate = {k: [] for k in k_values}
        
        for qr in queries_results:
            retrieved = qr.get("retrieved", [])
            relevant = qr.get("relevant", [])
            
            if not relevant:
                continue
            
            query_metrics = {"query_id": qr.get("query_id", ""), "metrics": {}}
            
            for k in k_values:
                recall = self.metrics.recall_at_k(retrieved, relevant, k)
                precision = self.metrics.precision_at_k(retrieved, relevant, k)
                hit_rate = self.metrics.hit_rate(retrieved, relevant, k)
                ndcg = self.metrics.ndcg(retrieved, relevant, k)
                
                all_recall[k].append(recall)
                all_precision[k].append(precision)
                all_hit_rate[k].append(hit_rate)
                all_ndcg[k].append(ndcg)
                
                query_metrics["metrics"][f"recall@{k}"] = recall
                query_metrics["metrics"][f"precision@{k}"] = precision
                query_metrics["metrics"][f"hit_rate@{k}"] = hit_rate
                query_metrics["metrics"][f"ndcg@{k}"] = ndcg
            
            mrr = self.metrics.mrr(retrieved, relevant)
            all_mrr.append(mrr)
            query_metrics["metrics"]["mrr"] = mrr
            
            results["per_query"].append(query_metrics)
        
        # Aggregate
        for k in k_values:
            results["aggregate"][f"recall@{k}"] = np.mean(all_recall[k]) if all_recall[k] else 0.0
            results["aggregate"][f"precision@{k}"] = np.mean(all_precision[k]) if all_precision[k] else 0.0
            results["aggregate"][f"hit_rate@{k}"] = np.mean(all_hit_rate[k]) if all_hit_rate[k] else 0.0
            results["aggregate"][f"ndcg@{k}"] = np.mean(all_ndcg[k]) if all_ndcg[k] else 0.0
        
        results["aggregate"]["mrr"] = np.mean(all_mrr) if all_mrr else 0.0
        results["aggregate"]["num_queries"] = len(queries_results)
        
        return results


# Example usage and testing
if __name__ == "__main__":
    # Test metrics
    metrics = RetrievalMetrics()
    
    retrieved = ["chunk_1", "chunk_4", "chunk_2", "chunk_5", "chunk_3"]
    relevant = ["chunk_1", "chunk_2", "chunk_3"]
    
    print("Testing Retrieval Metrics:")
    print(f"Retrieved: {retrieved}")
    print(f"Relevant: {relevant}")
    print()
    
    for k in [1, 3, 5]:
        print(f"k={k}:")
        print(f"  Recall@{k}: {metrics.recall_at_k(retrieved, relevant, k):.4f}")
        print(f"  Precision@{k}: {metrics.precision_at_k(retrieved, relevant, k):.4f}")
        print(f"  Hit Rate@{k}: {metrics.hit_rate(retrieved, relevant, k):.4f}")
        print(f"  nDCG@{k}: {metrics.ndcg(retrieved, relevant, k):.4f}")
        print(f"  F1@{k}: {metrics.f1_at_k(retrieved, relevant, k):.4f}")
    
    print(f"MRR: {metrics.mrr(retrieved, relevant):.4f}")
    print(f"AP: {metrics.average_precision(retrieved, relevant):.4f}")