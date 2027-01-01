# Division of labour

- cadre isn't the output of one reproducible pipeline. It holds what jobs bring in, plus the
  fixes people and agents make in between.
- The job does what can be programmed. The agent checks the result against the sources and
  helps to fix what is wrong. `fixing-data.md` says when to fix the job instead.
- The user goes through the fixes with the agent as a batch.

## Jobs supply data, cadre decides exposure

- Bring in as much as the source has, positions especially. The exposure rules are still
  changing.
- Following cadre's decisions is good: `wd_holders` reads the positions that are typed and in
  scope, so once a position gets a type, its holders start flowing. `evidence-chain.md`
  explains why the position comes first.
- Avoid making those decisions in the job, such as a list of position types that matter. A
  new policy in cadre would then change nothing.

The binding rules between the components are under "Boundaries" in the root `AGENTS.md`.
