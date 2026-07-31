import { render, screen } from "@testing-library/react";
import { PipelineProgress } from "./PipelineProgress";

const counts = {
  rawItems: 12,
  claims: 4,
  evidence: 7,
  events: 2,
  graphNodes: 8,
  graphEdges: 9
};

describe("PipelineProgress", () => {
  it("shows completed and active stages with live counts", () => {
    render(
      <PipelineProgress
        active
        counts={counts}
        phase="analyze"
        stages={[
          { stage: "extraction", status: "succeeded", message: "Four claims extracted" },
          { stage: "scoring", status: "running" }
        ]}
      />
    );

    expect(screen.getByText("Extract").closest("li")).toHaveClass("is-done");
    expect(screen.getByText("Score").closest("li")).toHaveClass("is-active");
    expect(screen.getByText("12")).toBeInTheDocument();
    expect(screen.getByText("Comparing evidence strength, disagreement, and independent support.")).toBeInTheDocument();
  });

  it("marks every stage complete when the run finishes", () => {
    render(<PipelineProgress active={false} complete counts={counts} phase="crawl" stages={[]} />);

    expect(screen.getByText("The source collection is ready to review.")).toBeInTheDocument();
    for (const label of ["Plan", "Collect", "Review"]) {
      expect(screen.getByText(label).closest("li")).toHaveClass("is-done");
    }
  });

  it("uses the persisted backend percentage and activity message", () => {
    render(
      <PipelineProgress
        active
        counts={counts}
        phase="crawl"
        progress={{
          phase: "crawl",
          stage: "discovery",
          percent: 62,
          message: "Searched 5 of 8 source queries.",
          elapsedSeconds: 9
        }}
        stages={[{ stage: "discovery", status: "started" }]}
      />
    );

    expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "62");
    expect(screen.getByText("Searched 5 of 8 source queries.")).toBeInTheDocument();
  });

  it("presents cancellation as a distinct terminal state", () => {
    render(
      <PipelineProgress
        active={false}
        cancelled
        counts={counts}
        phase="analyze"
        progress={{
          phase: "analyze",
          stage: "scoring",
          percent: 41,
          message: "Scoring evidence.",
          elapsedSeconds: 3
        }}
        stages={[{ stage: "scoring", status: "cancelled" }]}
      />
    );

    expect(screen.getByText("Cancelled")).toBeInTheDocument();
    expect(screen.getByText(/completed work remains visible in History/i)).toBeInTheDocument();
    expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "41");
    expect(screen.queryByText("Needs attention")).not.toBeInTheDocument();
  });

  it("uses persisted run timestamps for terminal duration over a stale progress frame", () => {
    render(
      <PipelineProgress
        active={false}
        complete
        counts={counts}
        finishedAt="2026-07-30T00:00:11Z"
        phase="analyze"
        progress={{
          phase: "analyze",
          stage: "complete",
          percent: 100,
          message: "Complete.",
          elapsedSeconds: 0
        }}
        stages={[]}
        startedAt="2026-07-30T00:00:00Z"
      />
    );

    expect(screen.getByLabelText("Elapsed time 11s")).toHaveTextContent("11s");
    expect(screen.queryByText("0s")).not.toBeInTheDocument();
  });

  it("does not turn restart recovery time into a fake pipeline duration", () => {
    render(
      <PipelineProgress
        active={false}
        counts={counts}
        failed
        finishedAt="2026-07-30T00:00:00Z"
        interrupted
        phase="full"
        stages={[]}
        startedAt="2026-01-01T00:00:00Z"
      />
    );

    expect(
      screen.getByLabelText("Duration unavailable because the run was interrupted")
    ).toHaveTextContent("Interrupted");
    expect(screen.queryByText(/m \d+s/)).not.toBeInTheDocument();
  });
});
