# Meta Responses

## 1. What was your AI use like for this challenge?
I used Claude Code for scaffolding (boilerplate classes, test data) and for brainstorming structure. It initially missed the division-by-zero edge case in the average-rate math, so I corrected that and verified the behavior with tests. I also used it as a rubber duck to talk through the commitment class hierarchy.

## 2. How long did this challenge take you?
About 14-15 hours total. The first few hours were spent reading through the codebase,
running it, and building a mental model of the technical flow and the business intent
behind discounts, rates, and commitments. I find that upfront time pays off by reducing
mistakes and surfacing better design options later.

## 3. What assumptions did you make along the way?
- Usage commitment fees use the weighted average discounted rate for matching rows.
  Example: if 60 GB-hrs cost $7.20 total, the average rate is $0.12 per GB-hr.
  If you are short by 40 GB-hrs, the fee is 40 * $0.12 = $4.80.
- If matching usage is zero, the average rate is treated as 0.
  Example: 0 GB-hrs means there is no rate to use, so the fee is $0.
- Service-filtered cost requests apply the same filter when calculating commitment fees.
  Example: asking for AmazonS3 costs only uses AmazonS3 commitments for the fee.

## 4. What tradeoffs or decisions, if any, did you make along the way?
- I kept the commitment model aligned with discounts/rates to keep the schema simple.
- I exposed a dedicated commitments endpoint and also returned commitments in `/api/discounts` for convenience.
- I used polymorphic commitment classes to keep fee math isolated and extensible.
- I tested fee math with in-memory DuckDB rather than spinning up Postgres to keep tests fast and focused.

## 5. Were there any parts of the instructions that were confusing or could be made more clear?
The meaning of "average rate" and how service-scoped costs should behave were not spelled out, so I made explicit assumptions and documented them.
