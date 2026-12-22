# 044: Count the interview's tokens only on the issues it created

- **Status:** draft
- **Owner:** Claude-generated
- **Phase:** v0.3.0 (milestone 2 on GitHub, issue #164)
- **Technical plan:** `docs/plans/044-interview-counts-only-its-own-issues.md` (written by the
  engineer after the ACs are approved)
- **Plan review:** needed
- **Source:** issue #164, asked by the owner on 2026-12-22. Amends spec 042 AC3 and AC7. For one
  case, replaces spec 034 AC5 and spec 042 AC4 and AC8. Changes page criteria MET-18 and MET-25.

## Goal

The issue interview in the owner's terminal puts its run records, tokens and cost only on the
issues it created, so the weekly metrics never charge an interview to another run's issue.

## Who it is for

- **The owner**, who runs the interview and reads the weekly metrics.

## Words

- **Own issue:** an issue that this terminal interview itself created. An issue that another
  interview, a person or any other run opened while the interview ran is never an own issue.

## Out of scope

- Runs that already report tokens and cost, including the interview on GitHub.
- Records of interviews run before this.
- Anything in spec 042 other than AC3, AC4, AC7 and AC8 as named above.
- Changing how the interview's questions are counted (spec 039).

## Journeys

1. **Interview.** The owner runs the interview and says yes to the draft. Each own issue gets a
   run record. At the end the terminal names those issues and the one that holds the tokens and
   cost.
2. **Another run at the same time.** Someone else opens an issue while the owner is being
   interviewed. That issue gets nothing from this interview.
3. **Some issues not certain.** The interview knows some of its own issues but cannot be sure it
   knows them all. The known ones get their records and the terminal says one may be without.
4. **No issue certain.** The interview cannot tell which issues are its own. It posts no record,
   and the terminal says that tokens and cost are unknown, and why.

## Assumptions

- "Another run" means another interview, a person, or any other run that opens an issue on the same
  project at the same time (issue #164, assumption).
- No screen changes, so no design step is needed (issue #164, assumption).
- The feature needs no new input, setting or access from the owner. The checks made before the
  interview starts stay those of spec 025 AC7 to AC10.

## Acceptance criteria

- **AC1** An issue that is not an own issue gets no run record, tokens or cost from the interview,
  and its own records stay as they are, even when the team opened it while the interview ran.
  (issue #164 decisions 1 and 3; amends spec 042 AC3)
- **AC2** Every own issue gets a run record from the interview, whatever other issues were opened
  before, between or after the own issues, and also when it was created after the owner cleared the
  conversation or changed the model. (issue #164 decision 1; edge case)
- **AC3** When one interview has several own issues, the lowest-numbered own issue holds the tokens
  and cost, and each other own issue's record names it and holds none. An issue that is not an own
  issue never holds them, even with a lower number. (issue #164 decision 2; replaces spec 042 AC7)
- **AC4** When the interview cannot tell that any issue is its own, and cannot tell that it created
  none, it posts no run record on any issue. (spec answer 1; replaces spec 034 AC5 and spec 042
  AC4 for this case)
- **AC5** In the case of AC4 the terminal says in one line that the interview could not tell which
  issues it created, that no run record was posted, that tokens and cost are unknown, and the
  reason. (issue #164 decision 4; spec answer 1)
- **AC6** In the case of AC4 the weekly metrics file gets nothing from the interview: no tokens, no
  cost and no run with unknown usage. (spec answer 1; replaces spec 042 AC8 for this case)
- **AC7** Not being able to tell which issues are its own never stops the interview and never
  changes its result: the issues created stay created and the exit code is the same. (issue #164
  decision 4)
- **AC8** When the interview cannot tell which issues are its own and the token numbers are also
  missing or cannot be understood, the terminal reports both reasons together. (upstream failure;
  several problems together)
- **AC9** When the interview knows some own issues but cannot be sure it knows them all, only the
  known ones get run records, and the lowest-numbered of them holds the tokens and cost as in AC3.
  (spec answer 2)
- **AC10** In the case of AC9 the terminal says in one line that an issue the interview created may
  be without a run record, and the reason. (spec answer 2)
- **AC11** At the end of an interview that posted at least one run record, the terminal names in one
  line the issues that got a record and the one that holds the tokens and cost, saying "unknown"
  when they are not known. (spec answer 3)
- **AC12** An issue whose run record could not be posted is not named in the line of AC11 as having
  one. When that is the issue meant to hold the tokens and cost, the line says that no issue holds
  them. (spec answer 3; spec 034 AC8)

## Decisions

- Issue #164, decisions 1 to 5, and its two assumptions.
- Owner, 2026-12-22, spec answers on issue #164: (1) with no own issue known, post no record, and
  the weekly file does not show the interview; (2) with some known, record those and say one may be
  missing; (3) the terminal names where the records went.
- Spec 002 AC31; spec 025 AC7 to AC10; spec 034 AC5 to AC8; spec 039 AC6; spec 042.
