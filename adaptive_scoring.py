"""
Adaptive Scoring Logic for Video-Based Learning System

This module calculates an adaptive score based on:
- Video engagement (boredom detection)
- Learning outcomes (quiz accuracy)
- Efficiency (playback speed vs correctness)
- Content consumption (skip percentage)
"""


class AdaptiveScorer:
    """
    Calculates adaptive scores for video-based learning sessions.
    
    Scoring prioritizes learning outcomes over behavioral signals,
    ensuring fairness while rewarding effective learning strategies.
    """
    
    def __init__(self):
        """Initialize the scorer with default weights."""
        # Weights: Learning outcome has highest priority
        self.learning_weight = 0.50  # 50% weight on quiz accuracy
        self.engagement_weight = 0.25  # 25% weight on engagement
        self.efficiency_weight = 0.25  # 25% weight on efficiency
        
        # Thresholds
        self.high_accuracy_threshold = 0.80  # ≥80% = high accuracy
        self.low_accuracy_threshold = 0.60  # <60% = low accuracy
    
    def calculate_score(
        self,
        total_video_length: float,
        boredom_percentage: float,
        playback_speed: float,
        quiz_score: float,
        quiz_total: float,
        skip_percentage: float
    ) -> dict:
        """
        Calculate adaptive score based on all input parameters.
        
        Args:
            total_video_length: Total video duration in seconds
            boredom_percentage: Percentage of video where boredom was detected (0-100)
            playback_speed: Playback speed used (1.0, 1.5, or 2.0)
            quiz_score: Number of correct quiz answers
            quiz_total: Total number of quiz questions
            skip_percentage: Percentage of video skipped (0-100)
        
        Returns:
            dict with 'score' (0-100) and 'explanation' (str)
        """
        # Calculate quiz accuracy (0-1)
        quiz_accuracy = quiz_score / quiz_total if quiz_total > 0 else 0.0
        quiz_accuracy_percent = quiz_accuracy * 100
        
        # Calculate component scores
        engagement_score = self._calculate_engagement_score(
            boredom_percentage, quiz_accuracy
        )
        
        learning_score = self._calculate_learning_score(quiz_accuracy)
        
        efficiency_score = self._calculate_efficiency_score(
            playback_speed, quiz_accuracy
        )
        
        # Apply skip penalty only if accuracy is low
        skip_penalty = self._calculate_skip_penalty(
            skip_percentage, quiz_accuracy
        )
        
        # Combine scores with weights
        base_score = (
            learning_score * self.learning_weight +
            engagement_score * self.engagement_weight +
            efficiency_score * self.efficiency_weight
        )
        
        # Apply skip penalty
        final_score = max(0, min(100, base_score - skip_penalty))
        
        # Generate explanation
        explanation = self._generate_explanation(
            final_score,
            quiz_accuracy_percent,
            boredom_percentage,
            playback_speed,
            skip_percentage,
            engagement_score,
            learning_score,
            efficiency_score,
            skip_penalty
        )
        
        return {
            "score": round(final_score, 2),
            "explanation": explanation,
            "components": {
                "learning_score": round(learning_score, 2),
                "engagement_score": round(engagement_score, 2),
                "efficiency_score": round(efficiency_score, 2),
                "skip_penalty": round(skip_penalty, 2)
            }
        }
    
    def _calculate_engagement_score(
        self, boredom_percentage: float, quiz_accuracy: float
    ) -> float:
        """
        Calculate engagement score based on boredom detection.
        
        Rules:
        - ≤25% boredom → no penalty (100 points)
        - 26-50% → small penalty (85 points)
        - 51-75% → medium penalty (70 points)
        - >75% → high penalty (50 points)
        - No penalty if quiz accuracy ≥80%
        """
        # If high accuracy, don't penalize boredom
        if quiz_accuracy >= self.high_accuracy_threshold:
            return 100.0
        
        # Apply boredom penalties
        if boredom_percentage <= 25:
            return 100.0
        elif boredom_percentage <= 50:
            return 85.0
        elif boredom_percentage <= 75:
            return 70.0
        else:  # >75%
            return 50.0
    
    def _calculate_learning_score(self, quiz_accuracy: float) -> float:
        """
        Calculate learning outcome score based on quiz accuracy.
        
        Directly maps quiz accuracy (0-1) to score (0-100).
        """
        return quiz_accuracy * 100
    
    def _calculate_efficiency_score(
        self, playback_speed: float, quiz_accuracy: float
    ) -> float:
        """
        Calculate efficiency score based on playback speed and correctness.
        
        Rules:
        - 1x speed → 100 points (baseline)
        - 1.5x speed → 95 points (slight efficiency gain)
        - 2x speed with high accuracy (≥80%) → 110 points (reward efficiency)
        - 2x speed with low accuracy (<80%) → 70 points (penalty)
        """
        if playback_speed == 1.0:
            return 100.0
        elif playback_speed == 1.5:
            return 95.0
        elif playback_speed == 2.0:
            # Reward efficiency if accuracy is high
            if quiz_accuracy >= self.high_accuracy_threshold:
                return 110.0  # Bonus for efficient learning
            else:
                return 70.0  # Penalty for rushing without understanding
        else:
            # Handle other speeds (interpolate or default)
            if playback_speed < 1.0:
                return 100.0  # Slower than 1x gets baseline
            elif playback_speed < 1.5:
                # Between 1x and 1.5x
                return 100.0 - (playback_speed - 1.0) * 10
            elif playback_speed < 2.0:
                # Between 1.5x and 2x
                if quiz_accuracy >= self.high_accuracy_threshold:
                    return 95.0 + (playback_speed - 1.5) * 30
                else:
                    return 95.0 - (playback_speed - 1.5) * 50
            else:
                # >2x speed
                if quiz_accuracy >= self.high_accuracy_threshold:
                    return 110.0  # Still reward if accurate
                else:
                    return max(50.0, 70.0 - (playback_speed - 2.0) * 20)
    
    def _calculate_skip_penalty(
        self, skip_percentage: float, quiz_accuracy: float
    ) -> float:
        """
        Calculate penalty for skipping content.
        
        Rules:
        - Only penalize if quiz accuracy <60%
        - Penalty increases with skip percentage
        """
        # No penalty if accuracy is acceptable
        if quiz_accuracy >= self.low_accuracy_threshold:
            return 0.0
        
        # Penalty scales with skip percentage
        # Max penalty of 15 points for 100% skip with low accuracy
        penalty = (skip_percentage / 100.0) * 15.0
        return penalty
    
    def _generate_explanation(
        self,
        final_score: float,
        quiz_accuracy_percent: float,
        boredom_percentage: float,
        playback_speed: float,
        skip_percentage: float,
        engagement_score: float,
        learning_score: float,
        efficiency_score: float,
        skip_penalty: float
    ) -> str:
        """Generate a human-readable explanation of the score."""
        parts = []
        
        # Learning outcome (most important)
        if quiz_accuracy_percent >= 80:
            parts.append(f"Excellent learning outcome ({quiz_accuracy_percent:.1f}% quiz accuracy)")
        elif quiz_accuracy_percent >= 60:
            parts.append(f"Good learning outcome ({quiz_accuracy_percent:.1f}% quiz accuracy)")
        else:
            parts.append(f"Learning outcome needs improvement ({quiz_accuracy_percent:.1f}% quiz accuracy)")
        
        # Engagement
        if boredom_percentage <= 25:
            parts.append("high engagement throughout")
        elif boredom_percentage <= 50:
            if quiz_accuracy_percent >= 80:
                parts.append("some boredom detected but strong performance")
            else:
                parts.append("moderate engagement")
        elif boredom_percentage <= 75:
            if quiz_accuracy_percent >= 80:
                parts.append("boredom detected but excellent comprehension")
            else:
                parts.append("low engagement")
        else:
            if quiz_accuracy_percent >= 80:
                parts.append("high boredom but exceptional learning")
            else:
                parts.append("very low engagement")
        
        # Efficiency
        if playback_speed == 2.0:
            if quiz_accuracy_percent >= 80:
                parts.append("efficient 2x speed learning rewarded")
            else:
                parts.append("2x speed without strong comprehension")
        elif playback_speed == 1.5:
            parts.append("moderate speed increase")
        else:
            parts.append("standard playback speed")
        
        # Skipping
        if skip_percentage > 0:
            if quiz_accuracy_percent < 60:
                parts.append(f"skipping ({skip_percentage:.1f}%) penalized due to low accuracy")
            else:
                parts.append(f"some content skipped but accuracy maintained")
        
        # Combine into explanation
        explanation = f"Score: {final_score:.1f}/100. "
        explanation += "Derived from: " + ", ".join(parts) + ". "
        explanation += f"Breakdown: Learning ({learning_score:.1f}%), "
        explanation += f"Engagement ({engagement_score:.1f}%), "
        explanation += f"Efficiency ({efficiency_score:.1f}%)"
        
        if skip_penalty > 0:
            explanation += f", Skip Penalty (-{skip_penalty:.1f}%)"
        
        return explanation


def calculate_adaptive_score_from_watch_data(
    watch_data: dict, quiz_score: float, quiz_total: float
) -> dict:
    """
    Convenience function to calculate score from watch data JSON structure.
    
    Args:
        watch_data: Dictionary with 'duration', 'events', 'bored_segments'
        quiz_score: Number of correct answers
        quiz_total: Total number of questions
    
    Returns:
        dict with 'score' and 'explanation'
    """
    scorer = AdaptiveScorer()
    
    # Extract data from watch_data
    total_video_length = watch_data.get("duration", 0)
    events = watch_data.get("events", [])
    bored_segments = watch_data.get("bored_segments", [])
    
    # Calculate boredom percentage
    if total_video_length > 0:
        boredom_percentage = (len(bored_segments) / total_video_length) * 100
    else:
        boredom_percentage = 0.0
    
    # Extract playback speed (default to 1.0, use most recent speed change)
    playback_speed = 1.0
    # Iterate backwards to get the most recent speed setting
    for event in reversed(events):
        if event.get("type") == "speed":
            playback_speed = event.get("rate", 1.0)
            break
    
    # Calculate skip percentage
    watched_seconds = set()
    for event in events:
        if event.get("type") == "timeupdate":
            time_val = int(event.get("time", 0))
            # Mark a 5-second window as watched
            for i in range(time_val, min(time_val + 5, int(total_video_length))):
                watched_seconds.add(i)
    
    if total_video_length > 0:
        watched_percentage = (len(watched_seconds) / total_video_length) * 100
        skip_percentage = max(0, 100 - watched_percentage)
    else:
        skip_percentage = 0.0
    
    # Calculate score
    return scorer.calculate_score(
        total_video_length=total_video_length,
        boredom_percentage=boredom_percentage,
        playback_speed=playback_speed,
        quiz_score=quiz_score,
        quiz_total=quiz_total,
        skip_percentage=skip_percentage
    )
