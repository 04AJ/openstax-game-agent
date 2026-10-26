# OpenStax Game Agent

An online game where undergraduate biology students apply concepts from [OpenStax Biology 2e](https://openstax.org/details/books/biology-2e) against an AI opponent that targets the concepts they find hardest.

This is a project by group **ARKX**:
Alexander Lyon, Ramadharsh Vanchinathan, Alan Johnson, and Xinghe Chen.

## Learning goals

- **Learners:** Undergraduate biology students using OpenStax Biology 2e.
- **Goal:** Help students build conceptual understanding, recognize their misconceptions, and apply concepts to new situations.

The game supports an existing course instead of replacing the instructor. Students play turns that require them to apply Biology 2e concepts, and the AI opponent shifts its play toward the concepts each student finds hardest.

## Learning science principle

We use Pasquinelli et al.'s (2021) definition of critical thinking: judging how reliable information is and matching your confidence to it. In the game, this works as a loop:

1. **Practice:** Students check the opponent's claims against cited Biology 2e passages and rate their confidence in their own moves.
2. **Analyze:** A learner model tracks gaps in understanding and in confidence calibration.
3. **Adapt:** The opponent's next challenges target those gaps [4].

## Scientific accuracy

The game can only diagnose misconceptions if the AI opponent is correct itself. Building on earlier retrieval-augmented tutors [2], the opponent uses **RAG-CoVe** (Retrieval-Augmented Generation with Chain-of-Verification) [1], which checks each claim against the textbook. The opponent's content is limited to what the textbook can verify.

## Integration

The game connects to the class's Biology 2e unit through the class orchestrator, so other teams' tools can reuse the learner data it produces.

## Evaluation

- **Measures:** Misconceptions recorded during play, and rubric-scored performance tasks compared against the unmodified chapter.
- **Biggest uncertainty:** Whether the learner model can reliably tell well-understood concepts from poorly understood ones. LLMs also struggle with counterfactual reasoning without fine-tuning, and misconception diagnosis often relies on richer signals such as eye tracking [3].

## Next steps

- Make the approach efficient enough to run on smaller models, for better accessibility.
- Test with more diverse student groups.
- Connect to the class orchestrator by Week 10 so game components can be reused in other teams' activities.

## References

1. RAG-CoVe for learning: https://dl.acm.org/doi/full/10.1145/3816713.3818221
2. A Retrieval-Augmented Generative AI Tutor for Sustainable Pathology Education in Resource-Constrained Higher Education: https://ieeexplore.ieee.org/document/11682109
3. Building a diagnostic model for misconceptions in physics education using eye tracking technology: https://journals.aps.org/prper/abstract/10.1103/ttrq-px6t
4. Capture-Calibrate-Coach: A Graph-Based Framework for Knowledge Monitoring Estimation and Adaptive Feedback: https://dl.acm.org/doi/abs/10.1007/978-3-032-29755-6_2
