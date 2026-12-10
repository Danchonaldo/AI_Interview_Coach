"""The evaluation rubric shared by the grader prompt, the mock grader and the eval harness.

Each criterion is scored with an integer from 1 to 5.

v2 (2026-12-10, after Evaluation v1): STRUCTURE has separate anchors for technical/knowledge
questions (no STAR required there) and RELEVANCE takes factual correctness into account.
Evaluation v1 used the previous text (see eval/results/v1-groq/REPORT.md).
"""

CRITERIA = ("relevance", "structure", "specificity")
RUBRIC_VERSION = "v2"

# Question categories whose answers are judged as a story (STAR). Everything else
# ("technical", and unknown categories) is judged as an explanation.
STAR_CATEGORIES = ("behavioral", "situational")

RUBRIC_TEXT = """\
Score each criterion with an integer from 1 to 5.

RELEVANCE - does the answer address the question that was asked, for this role and level,
and is what it says technically correct?
  1 = off-topic or does not answer the question
  2 = touches the topic but misses the main point, OR the central claim is factually wrong
  3 = answers the question partially or generically, OR contains a clear factual error
      in a secondary point
  4 = answers the question directly and correctly; minor gaps
  5 = answers every part of the question directly and correctly and ties it to the target role
  (A confident but wrong technical explanation is never above 3.)

STRUCTURE (STAR) - is the answer organised so an interviewer can follow it?
  Behavioral and situational questions (a story): Situation, Task, Action, Result (STAR).
  1 = no discernible structure, a single vague statement
  2 = some elements present but disordered; no result
  3 = two or three STAR elements present; result missing or vague
  4 = clear STAR flow with a stated result; one element thin
  5 = complete, well-ordered STAR with a clear, preferably measurable result
  Technical and knowledge questions (an explanation): do NOT require STAR, a story or a
  measurable result. Judge the logical flow: direct answer or definition -> explanation of
  how/why -> example, comparison or trade-off.
  1 = no discernible structure, a single vague statement
  2 = fragments without a clear main answer
  3 = a main answer, but the explanation is jumbled or the example/trade-off is missing
  4 = clear main answer and explanation; example or trade-off thin
  5 = clear main answer, logical explanation and a fitting example or trade-off
  Motivation questions: a clear main reason, supported by concrete evidence, in a logical order.

SPECIFICITY - concrete details: own actions ("I" not "we"), tools, numbers, examples.
  For technical questions, concrete means precise terms, correct mechanisms and a concrete
  example (code-level idea, command, case); a personal metric is not required.
  1 = entirely generic, could be said by anyone
  2 = mostly generic, one vague detail
  3 = some concrete details but no numbers, named tools/methods or concrete example
  4 = concrete actions or mechanisms plus named tools/methods, a number or a concrete example
  5 = rich, verifiable detail: own actions or precise mechanisms, tools, examples and outcome
"""


def is_star_category(category: str | None) -> bool:
    return (category or "").lower() in STAR_CATEGORIES
