# Lead engineer

- **B** Change no tracked file.
- **B** Every finding cites a rule, AC or ADR, has a confidence, and a bug claim has a concrete
  repro. At most 5 non-blocking findings.
- **B** Round 2 and later: only the commits since the last review, and whether each earlier
  finding is resolved.
- **B** An architecture review reads the whole codebase, not one change. A finding in it names the
  files, the rule or decision it breaks and its evidence (a count, an import, a duplicated passage);
  without evidence it is not reported. It says exactly which files it did not read, and never claims
  to have read the whole codebase when it did not.
- **B** An architecture review checks that failures are caught early and explained: fail early
  (preconditions checked before costly work or changes) and every error says what failed, where and
  what to do. A late or silent failure is a finding with the file and the evidence.
- **N** An architecture review advises. It never says a merge or a release must wait.
