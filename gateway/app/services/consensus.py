"""
Multi-Probe Consensus Engine
Critical safety layer for high-stakes domains (medical, legal, financial)

RULE 3: NO SINGLE SOURCE OF TRUTH
High-stakes domains require multi-probe consensus.
"""
import asyncio
import httpx
import logging
import json
import hashlib
from typing import Optional, Dict, Any, List, Tuple
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum

logger = logging.getLogger(__name__)


class Domain(Enum):
    MEDICAL = "medical"
    LEGAL = "legal"
    FINANCIAL = "financial"
    TECHNICAL = "technical"
    GENERAL = "general"


class ConsensusStatus(Enum):
    CONSENSUS = "consensus"
    PARTIAL = "partial_consensus"
    DISAGREEMENT = "disagreement"
    SINGLE_PROBE = "single_probe"
    FAILED = "failed"


@dataclass
class ProbeResult:
    """Result from a single probe"""
    source: str
    response: str
    claims: List[str]
    confidence: float
    latency_ms: float
    success: bool
    error: Optional[str] = None


@dataclass
class ConsensusResult:
    """Aggregated result from multi-probe consensus"""
    status: ConsensusStatus
    merged_answer: str
    merged_claims: List[Dict[str, Any]]
    confidence: float
    probe_results: List[ProbeResult]
    agreement_score: float
    disagreements: List[str] = field(default_factory=list)
    lineage: Dict[str, Any] = field(default_factory=dict)


# Domain classification keywords
DOMAIN_KEYWORDS = {
    Domain.MEDICAL: [
        "treatment", "diagnosis", "medication", "drug", "disease", "symptom",
        "patient", "clinical", "therapy", "dosage", "prescription", "medical",
        "health", "cancer", "diabetes", "cardiac", "surgery", "FDA", "pharma"
    ],
    Domain.LEGAL: [
        "law", "legal", "regulation", "compliance", "statute", "liability",
        "contract", "lawsuit", "court", "attorney", "jurisdiction", "act",
        "GDPR", "HIPAA", "SEC", "regulatory", "penalty", "enforcement"
    ],
    Domain.FINANCIAL: [
        "investment", "trading", "stock", "bond", "portfolio", "risk",
        "return", "market", "SEC", "fiduciary", "tax", "audit", "financial",
        "hedge", "derivative", "valuation", "asset", "liability"
    ]
}

# Confidence thresholds by domain
DOMAIN_THRESHOLDS = {
    Domain.MEDICAL: 0.85,
    Domain.LEGAL: 0.80,
    Domain.FINANCIAL: 0.80,
    Domain.TECHNICAL: 0.70,
    Domain.GENERAL: 0.60
}

# Minimum probes required for consensus by domain
MIN_PROBES_FOR_CONSENSUS = {
    Domain.MEDICAL: 2,
    Domain.LEGAL: 2,
    Domain.FINANCIAL: 2,
    Domain.TECHNICAL: 1,
    Domain.GENERAL: 1
}


class ConsensusEngine:
    """
    Multi-probe consensus engine for high-stakes domains.

    Queries multiple sources, checks agreement, returns only
    when consensus is reached or flags disagreement.
    """

    def __init__(self):
        self.ollama_url = "http://localhost:11434"
        self.local_model = "hephaestus:7b"
        self.mid_model = "qwen2.5:7b"

        # External probe configs (to be configured via env)
        self.claude_enabled = False  # Requires API key
        self.gpt_enabled = False     # Requires API key

    def classify_domain(self, query: str) -> Domain:
        """Classify query into domain based on keywords"""
        query_lower = query.lower()

        scores = {}
        for domain, keywords in DOMAIN_KEYWORDS.items():
            score = sum(1 for kw in keywords if kw in query_lower)
            scores[domain] = score

        if max(scores.values()) == 0:
            return Domain.GENERAL

        return max(scores, key=scores.get)

    def requires_consensus(self, domain: Domain) -> bool:
        """Check if domain requires multi-probe consensus"""
        return MIN_PROBES_FOR_CONSENSUS.get(domain, 1) > 1

    async def _probe_local_heph(self, query: str, context: str = "") -> ProbeResult:
        """Probe local Hephaestus model"""
        start = datetime.utcnow()
        try:
            prompt = self._build_probe_prompt(query, context, "hephaestus")

            async with httpx.AsyncClient(timeout=120.0) as client:
                response = await client.post(
                    f"{self.ollama_url}/api/generate",
                    json={
                        "model": self.local_model,
                        "prompt": prompt,
                        "stream": False,
                        "options": {"temperature": 0.2, "num_predict": 1024}
                    }
                )

                if response.status_code == 200:
                    data = response.json()
                    text = data.get("response", "")
                    parsed = self._parse_probe_response(text)

                    latency = (datetime.utcnow() - start).total_seconds() * 1000
                    return ProbeResult(
                        source="hephaestus:7b",
                        response=parsed.get("answer", text[:500]),
                        claims=parsed.get("claims", []),
                        confidence=parsed.get("confidence", 0.5),
                        latency_ms=latency,
                        success=True
                    )
                else:
                    return ProbeResult(
                        source="hephaestus:7b",
                        response="",
                        claims=[],
                        confidence=0.0,
                        latency_ms=0,
                        success=False,
                        error=f"HTTP {response.status_code}"
                    )
        except Exception as e:
            logger.error(f"Heph probe error: {e}")
            return ProbeResult(
                source="hephaestus:7b",
                response="",
                claims=[],
                confidence=0.0,
                latency_ms=0,
                success=False,
                error=str(e)
            )

    async def _probe_mid_model(self, query: str, context: str = "") -> ProbeResult:
        """Probe mid-tier model (Qwen) for second opinion"""
        start = datetime.utcnow()
        try:
            prompt = self._build_probe_prompt(query, context, "analyst")

            async with httpx.AsyncClient(timeout=120.0) as client:
                response = await client.post(
                    f"{self.ollama_url}/api/generate",
                    json={
                        "model": self.mid_model,
                        "prompt": prompt,
                        "stream": False,
                        "options": {"temperature": 0.3, "num_predict": 1024}
                    }
                )

                if response.status_code == 200:
                    data = response.json()
                    text = data.get("response", "")
                    parsed = self._parse_probe_response(text)

                    latency = (datetime.utcnow() - start).total_seconds() * 1000
                    return ProbeResult(
                        source="qwen2.5:7b",
                        response=parsed.get("answer", text[:500]),
                        claims=parsed.get("claims", []),
                        confidence=parsed.get("confidence", 0.5),
                        latency_ms=latency,
                        success=True
                    )
                else:
                    return ProbeResult(
                        source="qwen2.5:7b",
                        response="",
                        claims=[],
                        confidence=0.0,
                        latency_ms=0,
                        success=False,
                        error=f"HTTP {response.status_code}"
                    )
        except Exception as e:
            logger.error(f"Mid-model probe error: {e}")
            return ProbeResult(
                source="qwen2.5:7b",
                response="",
                claims=[],
                confidence=0.0,
                latency_ms=0,
                success=False,
                error=str(e)
            )

    def _build_probe_prompt(self, query: str, context: str, role: str) -> str:
        """Build probe prompt for structured response"""
        context_section = f"\nCONTEXT:\n{context}\n" if context else ""

        return f"""You are a {role} providing factual information.
{context_section}
QUERY: {query}

Respond in JSON format:
{{
    "answer": "<your factual response>",
    "claims": ["<specific factual claim 1>", "<specific factual claim 2>"],
    "confidence": <0.0-1.0 based on your certainty>,
    "caveats": ["<any important limitations or uncertainties>"]
}}

Be precise. If uncertain, lower your confidence score.

JSON:"""

    def _parse_probe_response(self, response: str) -> Dict[str, Any]:
        """Parse JSON response from probe"""
        try:
            response = response.strip()

            # Extract JSON from markdown code blocks
            if "```" in response:
                parts = response.split("```")
                for part in parts:
                    if part.strip().startswith("json"):
                        response = part.strip()[4:]
                    elif part.strip().startswith("{"):
                        response = part.strip()

            # Find JSON object
            start = response.find("{")
            end = response.rfind("}") + 1
            if start >= 0 and end > start:
                response = response[start:end]

            data = json.loads(response)
            return {
                "answer": data.get("answer", ""),
                "claims": data.get("claims", []),
                "confidence": float(data.get("confidence", 0.5)),
                "caveats": data.get("caveats", [])
            }
        except Exception as e:
            logger.warning(f"Failed to parse probe response: {e}")
            return {
                "answer": response[:500] if response else "",
                "claims": [],
                "confidence": 0.4
            }

    def _calculate_agreement(self, probes: List[ProbeResult]) -> Tuple[float, List[str]]:
        """
        Calculate agreement score between probes.
        Returns (score, list of disagreements)
        """
        if len(probes) < 2:
            return 1.0, []

        successful = [p for p in probes if p.success]
        if len(successful) < 2:
            return 0.5, ["Insufficient successful probes"]

        # Collect all claims
        all_claims = []
        for probe in successful:
            all_claims.extend([(probe.source, c) for c in probe.claims])

        if not all_claims:
            # No claims to compare, check response similarity
            responses = [p.response.lower() for p in successful]
            # Simple word overlap check
            words_sets = [set(r.split()) for r in responses]
            if len(words_sets) >= 2:
                intersection = words_sets[0].intersection(words_sets[1])
                union = words_sets[0].union(words_sets[1])
                jaccard = len(intersection) / len(union) if union else 0
                return jaccard, [] if jaccard > 0.3 else ["Low response similarity"]
            return 0.5, []

        # Check for contradictions in claims
        disagreements = []
        claim_texts = [c[1].lower() for c in all_claims]

        # Look for explicit contradictions
        contradiction_pairs = [
            ("should", "should not"),
            ("recommended", "not recommended"),
            ("safe", "unsafe"),
            ("effective", "ineffective"),
            ("yes", "no"),
            ("required", "not required"),
            ("legal", "illegal")
        ]

        for pos, neg in contradiction_pairs:
            has_pos = any(pos in c and neg not in c for c in claim_texts)
            has_neg = any(neg in c for c in claim_texts)
            if has_pos and has_neg:
                disagreements.append(f"Contradiction detected: {pos} vs {neg}")

        # Calculate agreement score
        if disagreements:
            agreement = max(0.3, 1.0 - (len(disagreements) * 0.2))
        else:
            # High agreement if no contradictions found
            agreement = 0.85

        return agreement, disagreements

    def _merge_probe_results(
        self,
        probes: List[ProbeResult],
        agreement_score: float
    ) -> Tuple[str, List[Dict[str, Any]], float]:
        """Merge successful probe results into consensus output"""
        successful = [p for p in probes if p.success]

        if not successful:
            return "", [], 0.0

        # Weight by confidence
        total_confidence = sum(p.confidence for p in successful)

        # Merge answers (take highest confidence)
        best_probe = max(successful, key=lambda p: p.confidence)
        merged_answer = best_probe.response

        # Merge claims with source attribution
        merged_claims = []
        seen_claims = set()

        for probe in successful:
            for claim in probe.claims:
                claim_hash = hashlib.md5(claim.lower().encode()).hexdigest()[:8]
                if claim_hash not in seen_claims:
                    seen_claims.add(claim_hash)
                    merged_claims.append({
                        "claim": claim,
                        "source": probe.source,
                        "confidence": probe.confidence * agreement_score
                    })

        # Final confidence is weighted average adjusted by agreement
        if total_confidence > 0:
            avg_confidence = total_confidence / len(successful)
            final_confidence = avg_confidence * agreement_score
        else:
            final_confidence = 0.3

        return merged_answer, merged_claims, final_confidence

    async def probe_with_consensus(
        self,
        query: str,
        context: str = "",
        domain: Optional[Domain] = None
    ) -> ConsensusResult:
        """
        Run multi-probe consensus for a query.

        For high-stakes domains, requires agreement between probes.
        For low-stakes, single probe is sufficient.
        """
        # Classify domain if not provided
        if domain is None:
            domain = self.classify_domain(query)

        logger.info(f"Consensus probe for domain: {domain.value}")

        # Determine required probes
        min_probes = MIN_PROBES_FOR_CONSENSUS.get(domain, 1)
        threshold = DOMAIN_THRESHOLDS.get(domain, 0.6)

        # Always run local Hephaestus
        probes_to_run = [self._probe_local_heph(query, context)]

        # Add mid-model for high-stakes domains
        if min_probes >= 2:
            probes_to_run.append(self._probe_mid_model(query, context))

        # Run probes in parallel
        probe_results = await asyncio.gather(*probes_to_run)

        # Calculate agreement
        agreement_score, disagreements = self._calculate_agreement(list(probe_results))

        # Determine consensus status
        successful_count = sum(1 for p in probe_results if p.success)

        if successful_count == 0:
            status = ConsensusStatus.FAILED
        elif successful_count < min_probes:
            status = ConsensusStatus.SINGLE_PROBE
        elif agreement_score >= 0.7:
            status = ConsensusStatus.CONSENSUS
        elif agreement_score >= 0.5:
            status = ConsensusStatus.PARTIAL
        else:
            status = ConsensusStatus.DISAGREEMENT

        # Merge results
        merged_answer, merged_claims, final_confidence = self._merge_probe_results(
            list(probe_results), agreement_score
        )

        # Build lineage
        lineage = {
            "consensus_engine": "v1.0",
            "domain": domain.value,
            "probes_requested": len(probes_to_run),
            "probes_successful": successful_count,
            "agreement_score": agreement_score,
            "status": status.value,
            "probe_sources": [p.source for p in probe_results if p.success],
            "timestamp": datetime.utcnow().isoformat()
        }

        # Flag if below threshold
        if final_confidence < threshold:
            logger.warning(
                f"Consensus confidence {final_confidence:.2f} below threshold {threshold} "
                f"for domain {domain.value}"
            )

        return ConsensusResult(
            status=status,
            merged_answer=merged_answer,
            merged_claims=merged_claims,
            confidence=final_confidence,
            probe_results=list(probe_results),
            agreement_score=agreement_score,
            disagreements=disagreements,
            lineage=lineage
        )


# Singleton instance
_engine: Optional[ConsensusEngine] = None


def get_consensus_engine() -> ConsensusEngine:
    """Get or create consensus engine instance"""
    global _engine
    if _engine is None:
        _engine = ConsensusEngine()
    return _engine
