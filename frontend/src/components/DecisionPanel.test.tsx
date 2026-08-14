import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { criticalDiagnostic, diagnostic } from "../test/fixtures";
import { DecisionPanel } from "./DecisionPanel";

describe("DecisionPanel", () => {
  it("renders causes as ordinal bands and keeps the unvalidated notice visible", () => {
    render(<DecisionPanel diagnostic={diagnostic} onAnswer={vi.fn()} />);
    expect(screen.getByText("البطارية ضعيفة")).toBeInTheDocument();
    expect(screen.getByText("الأقرب حسب الأعراض")).toBeInTheDocument();
    expect(screen.getByText(/غير مراجَعة من ميكانيكي مؤهل/)).toBeInTheDocument();
    expect(screen.queryByText(/%/)).not.toBeInTheDocument();
  });

  it("puts a stop-driving alert before diagnostic details", () => {
    render(<DecisionPanel diagnostic={criticalDiagnostic} onAnswer={vi.fn()} />);
    const alert = screen.getByRole("alert", { name: "ما تسوقش العربية" });
    expect(alert).toBeInTheDocument();
    expect(screen.getByText("مساعدة طوارئ أو ونش")).toBeInTheDocument();
  });

  it("sends a structured follow-up option", () => {
    const answer = vi.fn();
    render(<DecisionPanel diagnostic={diagnostic} onAnswer={answer} />);
    fireEvent.click(screen.getByRole("button", { name: /أيوه/ }));
    expect(answer).toHaveBeenCalledWith("أيوه");
  });
});
