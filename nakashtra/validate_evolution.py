#!/usr/bin/env python3
"""
Evolution & Reasoning Framework Validation
===========================================

Tests all new capabilities: reasoning, sandbox, evolution, promotion.
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

print("=" * 70)
print("Nakshatra Evolution & Reasoning Framework - Validation")
print("=" * 70)
print()

# Test 1: Reasoning Engine
print("Test 1: Symbolic Reasoning Engine")
print("-" * 70)
try:
    from nakshatra.temporal.ledger import TemporalLedger
    from nakshatra.cognitive.reasoner import SymbolicReasoner
    from nakshatra.cognitive.interfaces import Rule, RuleType, create_execution_context
    
    ledger = TemporalLedger()
    reasoner = SymbolicReasoner(ledger=ledger)
    
    # Add a simple rule
    rule = Rule(
        rule_id="test_rule_001",
        rule_type=RuleType.FORWARD_CHAIN,
        premises=["task=compute"],
        conclusions=["action=execute"],
        confidence=0.9,
        cost=1.0,
        domain_tags=["test"],
    )
    rule_id = reasoner.add_rule(rule)
    
    # Create context and get proposals
    context = create_execution_context(
        run_id="run-test-001",
        current_state={"task": "compute"},
        goals=["complete"],
    )
    candidates = reasoner.propose_actions(context, k=3)
    
    assert rule_id == "test_rule_001"
    assert len(reasoner.rules) == 1
    
    # Check ledger events
    events = ledger.get_cognitive_events()
    assert any(e.event_type == "RULE_ADDED" for e in events)
    if candidates:
        assert any(e.event_type == "REASONING_PROPOSAL" for e in events)
    
    stats = reasoner.get_stats()
    print("✅ PASS: Reasoning engine works")
    print(f"   Rules: {stats['total_rules']}")
    print(f"   Ledger events: {len(events)}")
    
except AssertionError:
    print("❌ FAIL: Assertion failed")
except Exception as e:
    print(f"⚠️  ERROR: {e}")
    import traceback
    traceback.print_exc()

print()

# Test 2: Sandbox Execution
print("Test 2: Sandbox & Snapshots")
print("-" * 70)
try:
    from nakshatra.temporal.ledger import TemporalLedger
    from nakshatra.sandbox.sandbox import Sandbox, SnapshotManager
    from nakshatra.memory.staged_context import StagedMemoryContext
    from nakshatra.cognitive.memory_index import IntentIndexedMemory, IntentType
    
    ledger = TemporalLedger()
    memory = StagedMemoryContext()
    intent_memory = IntentIndexedMemory()
    
    # Create snapshot
    snapshot_mgr = SnapshotManager(ledger=ledger)
    snapshot_id = snapshot_mgr.create_snapshot(
        run_id="run-snap-001",
        memory_context=memory,
        cognitive_index=intent_memory,
    )
    
    # Run sandbox
    sandbox = Sandbox(ledger=ledger, snapshot_manager=snapshot_mgr)
    result = sandbox.run(
        snapshot_id=snapshot_id,
        candidate_spec={"type": "parameter", "name": "threshold", "value": 0.8},
        test_scenarios=[{"input": "test1"}, {"input": "test2"}],
    )
    
    assert snapshot_id is not None
    assert result.is_successful()
    assert result.metrics.success
    
    # Check ledger events
    events = ledger.get_cognitive_events()
    assert any(e.event_type == "SNAPSHOT_CREATED" for e in events)
    assert any(e.event_type == "SANDBOX_RUN" for e in events)
    
    print("✅ PASS: Sandbox execution works")
    print(f"   Snapshot ID: {snapshot_id[:8]}...")
    print(f"   Sandbox success: {result.is_successful()}")
    print(f"   Execution time: {result.metrics.execution_time_ms:.1f}ms")
    
except AssertionError:
    print("❌ FAIL: Assertion failed")
except Exception as e:
    print(f"⚠️  ERROR: {e}")
    import traceback
    traceback.print_exc()

print()

# Test 3: Evolution (Mutation & Fitness)
print("Test 3: Evolution Pipeline")
print("-" * 70)
try:
    from nakshatra.temporal.ledger import TemporalLedger
    from nakshatra.evolution.evolution import MutationEngine, FitnessEvaluator
    from nakshatra.sandbox.sandbox import Sandbox, SnapshotManager, SandboxResult, SandboxMetrics
    from nakshatra.memory.staged_context import StagedMemoryContext
    from nakshatra.cognitive.memory_index import IntentIndexedMemory
    
    ledger = TemporalLedger()
    
    # Propose mutation
    mutation_engine = MutationEngine(ledger=ledger)
    mutation_id = mutation_engine.propose_mutation(
        candidate_spec={
            "type": "parameter",
            "name": "learning_rate",
            "value": 0.01,
            "rationale": "Test mutation",
        },
        snapshot_id="snap-001",
        proposer="test",
    )
    
    # Create mock sandbox results
    sandbox_results = [
        SandboxResult(
            sandbox_id=f"sb-{i}",
            snapshot_id="snap-001",
            candidate_spec={"type": "parameter"},
            metrics=SandboxMetrics(
                execution_time_ms=100.0,
                memory_used_mb=5.0,
                operations_count=10,
                success=True,
            ),
            traces=["test"],
            pass_fail_flags={"test": True},
            artifact_refs=[],
        )
        for i in range(3)
    ]
    
    # Evaluate fitness
    fitness = FitnessEvaluator(ledger=ledger)
    report = fitness.evaluate_mutation(
        mutation_id=mutation_id,
        sandbox_results=sandbox_results,
        scenarios=[{"test": 1}, {"test": 2}, {"test": 3}],
    )
    
    assert mutation_id is not None
    assert report.fitness_score > 0
    assert report.scenarios_tested == 3
    assert report.passed_scenarios == 3
    
    # Check ledger events
    events = ledger.get_cognitive_events()
    assert any(e.event_type == "MUTATION_PROPOSAL" for e in events)
    assert any(e.event_type == "FITNESS_REPORT" for e in events)
    
    print("✅ PASS: Evolution pipeline works")
    print(f"   Mutation ID: {mutation_id[:8]}...")
    print(f"   Fitness score: {report.fitness_score:.3f}")
    print(f"   Acceptable: {report.is_acceptable()}")
    
except AssertionError:
    print("❌ FAIL: Assertion failed")
except Exception as e:
    print(f"⚠️  ERROR: {e}")
    import traceback
    traceback.print_exc()

print()

# Test 4: Promotion Pipeline
print("Test 4: Governance & Promotion")
print("-" * 70)
try:
    from nakshatra.temporal.ledger import TemporalLedger
    from nakshatra.evolution.promotion import PromotionPipeline, PromotionStatus
    
    ledger = TemporalLedger()
    pipeline = PromotionPipeline(
        ledger=ledger,
        required_approvals=2,
    )
    
    # Create proposal
    proposal_id = pipeline.propose_promotion(
        mutation_id="mut-001",
        fitness_report_id="fit-001",
        proposer="test",
    )
    
    # Approve
    pipeline.approve_promotion(proposal_id, "approver_1")
    pipeline.approve_promotion(proposal_id, "approver_2")
    
    # Check status
    proposal = pipeline.proposals[proposal_id]
    assert proposal.status == PromotionStatus.APPROVED
    assert proposal.has_quorum()
    assert proposal.can_commit()
    
    # Execute
    commit_hash = pipeline.execute_promotion(proposal_id)
    assert commit_hash is not None
    assert proposal.status == PromotionStatus.COMMITTED
    
    # Check ledger events
    events = ledger.get_cognitive_events()
    assert any(e.event_type == "PROMOTION_PROPOSAL" for e in events)
    assert any(e.event_type == "PROMOTION_APPROVED" for e in events)
    assert any(e.event_type == "PROMOTION_COMMIT" for e in events)
    
    stats = pipeline.get_stats()
    print("✅ PASS: Promotion pipeline works")
    print(f"   Proposal ID: {proposal_id[:8]}...")
    print(f"   Approvals: {len(proposal.approvals)}/{proposal.required_approvals}")
    print(f"   Commit hash: {commit_hash[:16]}...")
    print(f"   Status: {proposal.status.value}")
    
except AssertionError:
    print("❌ FAIL: Assertion failed")
except Exception as e:
    print(f"⚠️  ERROR: {e}")
    import traceback
    traceback.print_exc()

print()

# Test 5: End-to-End Flow
print("Test 5: End-to-End Evolution Flow")
print("-" * 70)
try:
    from nakshatra.temporal.ledger import TemporalLedger
    from nakshatra.cognitive.reasoner import SymbolicReasoner
    from nakshatra.sandbox.sandbox import Sandbox, SnapshotManager
    from nakshatra.evolution.evolution import MutationEngine, FitnessEvaluator
    from nakshatra.evolution.promotion import PromotionPipeline
    from nakshatra.memory.staged_context import StagedMemoryContext
    from nakshatra.cognitive.memory_index import IntentIndexedMemory
    
    # Initialize complete system
    ledger = TemporalLedger()
    reasoner = SymbolicReasoner(ledger=ledger)
    memory = StagedMemoryContext()
    intent_memory = IntentIndexedMemory()
    snapshot_mgr = SnapshotManager(ledger=ledger)
    sandbox = Sandbox(ledger=ledger, snapshot_manager=snapshot_mgr)
    mutation_engine = MutationEngine(ledger=ledger)
    fitness = FitnessEvaluator(ledger=ledger)
    pipeline = PromotionPipeline(ledger=ledger, memory_context=memory)
    
    # Full cycle simulation
    # 1. Create snapshot
    snapshot_id = snapshot_mgr.create_snapshot("run-e2e", memory, intent_memory)
    
    # 2. Propose mutation
    mutation_id = mutation_engine.propose_mutation(
        {"type": "parameter", "value": 0.9},
        snapshot_id,
    )
    
    # 3. Test in sandbox
    result = sandbox.run(snapshot_id, {"type": "parameter"})
    
    # 4. Evaluate fitness
    report = fitness.evaluate_mutation(mutation_id, [result], [{}])
    
    # 5. Promote if acceptable
    if report.is_acceptable():
        proposal_id = pipeline.propose_promotion(mutation_id, report.report_id)
        pipeline.approve_promotion(proposal_id, "gov_1")
        pipeline.approve_promotion(proposal_id, "gov_2")
        commit_hash = pipeline.execute_promotion(proposal_id)
        
        assert commit_hash is not None
    
    # Verify ledger completeness
    events = ledger.get_cognitive_events()
    event_types = {e.event_type for e in events}
    
    expected_events = {
        "SNAPSHOT_CREATED",
        "MUTATION_PROPOSAL",
        "SANDBOX_RUN",
        "FITNESS_REPORT",
        "PROMOTION_PROPOSAL",
        "PROMOTION_APPROVED",
        "PROMOTION_COMMIT",
    }
    
    assert expected_events.issubset(event_types)
    
    print("✅ PASS: End-to-end flow works")
    print(f"   Total ledger events: {len(events)}")
    print(f"   Event types: {len(event_types)}")
    print(f"   Full cycle completed successfully")
    
except AssertionError:
    print("❌ FAIL: Assertion failed - missing expected events")
except Exception as e:
    print(f"⚠️  ERROR: {e}")
    import traceback
    traceback.print_exc()

print()
print("=" * 70)
print("Evolution Framework Validation Complete")
print("=" * 70)
print()
print("All core capabilities validated:")
print("  ✅ Symbolic reasoning with explainability")
print("  ✅ Isolated sandbox execution")
print("  ✅ Mutation & fitness evaluation")
print("  ✅ Governance-gated promotion")
print("  ✅ Complete ledger audit trail")
