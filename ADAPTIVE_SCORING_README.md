# Adaptive Scoring System

## Overview

The adaptive scoring system evaluates video-based learning sessions by combining multiple factors: learning outcomes, engagement, efficiency, and content consumption. The system prioritizes learning outcomes over behavioral signals to ensure fairness.

## Inputs

The scoring system uses the following inputs:

1. **Total Video Length** - Duration of the video in seconds
2. **Boredom Percentage** - Percentage of video timeline where boredom was detected via webcam (0-100%)
3. **Playback Speed** - Speed used during playback (1x, 1.5x, 2x, or other)
4. **Quiz Score** - Number of correct answers (0-10 or any range)
5. **Quiz Total** - Total number of quiz questions
6. **Skip Percentage** - Percentage of video content skipped (0-100%)

## Scoring Rules

### 1. Engagement Score (25% weight)

Based on boredom detection:
- **≤25% boredom** → 100 points (no penalty)
- **26-50% boredom** → 85 points (small penalty)
- **51-75% boredom** → 70 points (medium penalty)
- **>75% boredom** → 50 points (high penalty)
- **Exception**: No penalty if quiz accuracy ≥80%

### 2. Learning Outcome Score (50% weight)

Directly maps quiz accuracy to score:
- **100% accuracy** → 100 points
- **80% accuracy** → 80 points
- **0% accuracy** → 0 points

This component has the highest weight, ensuring learning outcomes are prioritized.

### 3. Efficiency Score (25% weight)

Based on playback speed and correctness:
- **1x speed** → 100 points (baseline)
- **1.5x speed** → 95 points (slight efficiency gain)
- **2x speed with ≥80% accuracy** → 110 points (reward efficiency)
- **2x speed with <80% accuracy** → 70 points (penalty for rushing)

### 4. Skip Penalty

Applied only if quiz accuracy <60%:
- Penalty scales with skip percentage
- Maximum penalty: 15 points (for 100% skip with low accuracy)
- No penalty if accuracy ≥60%

## Final Score Calculation

```
Base Score = (Learning × 50%) + (Engagement × 25%) + (Efficiency × 25%)
Final Score = Base Score - Skip Penalty
Final Score = Clamped to 0-100 range
```

## Usage

### Basic Usage

```python
from adaptive_scoring import AdaptiveScorer

scorer = AdaptiveScorer()
result = scorer.calculate_score(
    total_video_length=100,
    boredom_percentage=30,
    playback_speed=2.0,
    quiz_score=9,
    quiz_total=10,
    skip_percentage=0
)

print(f"Score: {result['score']}/100")
print(f"Explanation: {result['explanation']}")
```

### Using Watch Data

```python
from adaptive_scoring import calculate_adaptive_score_from_watch_data

# Load watch data JSON
with open("watch_data.json") as f:
    watch_data = json.load(f)

result = calculate_adaptive_score_from_watch_data(
    watch_data, 
    quiz_score=8, 
    quiz_total=10
)
```

## Example Scenarios

### Scenario 1: High Accuracy, High Boredom, 2x Speed
- Quiz: 9/10 (90%)
- Boredom: 60%
- Speed: 2x
- **Result**: 97.5/100
- **Reasoning**: High accuracy triggers efficiency reward and ignores boredom penalty

### Scenario 2: Low Accuracy, High Boredom, 2x Speed
- Quiz: 5/10 (50%)
- Boredom: 70%
- Speed: 2x
- **Result**: 60.0/100
- **Reasoning**: Both boredom and speed penalties apply due to low accuracy

### Scenario 3: High Accuracy with Skipping
- Quiz: 8.5/10 (85%)
- Skip: 30%
- **Result**: 92.5/100
- **Reasoning**: Skipping not penalized due to high accuracy

### Scenario 4: Low Accuracy with Skipping
- Quiz: 5/10 (50%)
- Skip: 40%
- **Result**: 69.0/100
- **Reasoning**: Skip penalty applied due to low accuracy

## Integration

The scoring system is integrated into the Flask application's `/save_score` endpoint. The adaptive score is automatically calculated and included in the API response:

```json
{
    "status": "saved",
    "adaptive_score": 92.5,
    "adaptive_score_explanation": "Score: 92.5/100. Derived from: ...",
    "adaptive_score_components": {
        "learning_score": 85.0,
        "engagement_score": 100.0,
        "efficiency_score": 95.0,
        "skip_penalty": 0.0
    }
}
```

The frontend displays the adaptive score in the feedback modal after quiz completion.

## Fairness Principles

1. **Learning outcomes have higher weight** (50%) than behavioral signals (25% each)
2. **High accuracy (≥80%)** protects against boredom and speed penalties
3. **Efficiency is rewarded** only when combined with strong comprehension
4. **Skipping is penalized** only when learning outcomes are poor

This ensures that students who demonstrate strong learning outcomes are not unfairly penalized for their learning style preferences.
