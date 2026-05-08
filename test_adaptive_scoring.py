"""
Test script for adaptive scoring logic.

This demonstrates various scenarios and how the scoring system adapts.
"""

from adaptive_scoring import AdaptiveScorer


def test_scenarios():
    """Test various scoring scenarios."""
    scorer = AdaptiveScorer()
    
    print("=" * 80)
    print("ADAPTIVE SCORING TEST SCENARIOS")
    print("=" * 80)
    print()
    
    # Scenario 1: High accuracy, high boredom, 2x speed
    # Should reward efficiency, ignore boredom penalty
    print("Scenario 1: High Accuracy (90%), High Boredom (60%), 2x Speed")
    print("-" * 80)
    result1 = scorer.calculate_score(
        total_video_length=100,
        boredom_percentage=60,
        playback_speed=2.0,
        quiz_score=9,
        quiz_total=10,
        skip_percentage=0
    )
    print(f"Score: {result1['score']}/100")
    print(f"Explanation: {result1['explanation']}")
    print(f"Components: {result1['components']}")
    print()
    
    # Scenario 2: Low accuracy, high boredom, 2x speed
    # Should penalize both boredom and speed
    print("Scenario 2: Low Accuracy (50%), High Boredom (70%), 2x Speed")
    print("-" * 80)
    result2 = scorer.calculate_score(
        total_video_length=100,
        boredom_percentage=70,
        playback_speed=2.0,
        quiz_score=5,
        quiz_total=10,
        skip_percentage=0
    )
    print(f"Score: {result2['score']}/100")
    print(f"Explanation: {result2['explanation']}")
    print(f"Components: {result2['components']}")
    print()
    
    # Scenario 3: High accuracy, low boredom, skipping
    # Should not penalize skipping due to high accuracy
    print("Scenario 3: High Accuracy (85%), Low Boredom (20%), Skipping (30%)")
    print("-" * 80)
    result3 = scorer.calculate_score(
        total_video_length=100,
        boredom_percentage=20,
        playback_speed=1.0,
        quiz_score=8.5,
        quiz_total=10,
        skip_percentage=30
    )
    print(f"Score: {result3['score']}/100")
    print(f"Explanation: {result3['explanation']}")
    print(f"Components: {result3['components']}")
    print()
    
    # Scenario 4: Low accuracy, skipping
    # Should penalize skipping
    print("Scenario 4: Low Accuracy (50%), Skipping (40%)")
    print("-" * 80)
    result4 = scorer.calculate_score(
        total_video_length=100,
        boredom_percentage=15,
        playback_speed=1.0,
        quiz_score=5,
        quiz_total=10,
        skip_percentage=40
    )
    print(f"Score: {result4['score']}/100")
    print(f"Explanation: {result4['explanation']}")
    print(f"Components: {result4['components']}")
    print()
    
    # Scenario 5: Perfect score, perfect engagement
    print("Scenario 5: Perfect Score (100%), Perfect Engagement (10% boredom)")
    print("-" * 80)
    result5 = scorer.calculate_score(
        total_video_length=100,
        boredom_percentage=10,
        playback_speed=1.0,
        quiz_score=10,
        quiz_total=10,
        skip_percentage=0
    )
    print(f"Score: {result5['score']}/100")
    print(f"Explanation: {result5['explanation']}")
    print(f"Components: {result5['components']}")
    print()
    
    # Scenario 6: High accuracy with 1.5x speed
    print("Scenario 6: High Accuracy (85%), 1.5x Speed, Moderate Boredom (35%)")
    print("-" * 80)
    result6 = scorer.calculate_score(
        total_video_length=100,
        boredom_percentage=35,
        playback_speed=1.5,
        quiz_score=8.5,
        quiz_total=10,
        skip_percentage=5
    )
    print(f"Score: {result6['score']}/100")
    print(f"Explanation: {result6['explanation']}")
    print(f"Components: {result6['components']}")
    print()


if __name__ == "__main__":
    test_scenarios()
