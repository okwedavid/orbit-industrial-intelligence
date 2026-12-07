import { render, screen, fireEvent } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { PageHeader, Section, DemoBadge, StatusBadge, StatusDot, Empty, ErrorBox, Toast, Tabs } from "./ui";

describe("PageHeader", () => {
  it("renders the title and subtitle", () => {
    render(<PageHeader title="Predict" subtitle="Anomaly screening" />);
    expect(screen.getByRole("heading", { name: "Predict" })).toBeInTheDocument();
    expect(screen.getByText("Anomaly screening")).toBeInTheDocument();
  });

  it("renders an actions slot", () => {
    render(<PageHeader title="Assets" actions={<button>Export</button>} />);
    expect(screen.getByRole("button", { name: "Export" })).toBeInTheDocument();
  });
});

describe("Section", () => {
  it("renders the `right` header slot used across pages", () => {
    render(
      <Section title="Sensor history" right={<span>4 channels</span>}>
        <p>body</p>
      </Section>,
    );
    expect(screen.getByText("Sensor history")).toBeInTheDocument();
    expect(screen.getByText("4 channels")).toBeInTheDocument();
    expect(screen.getByText("body")).toBeInTheDocument();
  });
});

describe("DemoBadge", () => {
  it("always says DEMO so demo data is unmistakable", () => {
    render(<DemoBadge />);
    expect(screen.getByText("DEMO")).toBeInTheDocument();
  });
});

describe("StatusBadge / StatusDot", () => {
  it("humanises underscore statuses", () => {
    render(<StatusBadge status="awaiting_parts" />);
    expect(screen.getByText(/awaiting parts/i)).toBeInTheDocument();
  });

  it("uses the label override when provided", () => {
    render(<StatusBadge status="operational" label="Running" />);
    expect(screen.getByText("Running")).toBeInTheDocument();
  });

  it("renders an accessible status dot", () => {
    const { container } = render(<StatusDot status="critical" />);
    expect(container.querySelector(".status-dot")).toBeTruthy();
  });
});

describe("Tabs", () => {
  it("marks the active tab and fires onChange", () => {
    const onChange = vi.fn();
    render(
      <Tabs
        tabs={[
          { id: "a", label: "Overview" },
          { id: "b", label: "History", count: 3 },
        ]}
        active="a"
        onChange={onChange}
      />,
    );
    const [first, second] = screen.getAllByRole("tab");
    expect(first).toHaveAttribute("aria-selected", "true");
    expect(second).toHaveAttribute("aria-selected", "false");
    expect(screen.getByText("3")).toBeInTheDocument();
    fireEvent.click(second);
    expect(onChange).toHaveBeenCalledWith("b");
  });
});

describe("Empty", () => {
  it("states what is missing and offers an action", () => {
    render(<Empty title="No machines found" hint="Adjust filters" action={<button>Add</button>} />);
    expect(screen.getByText("No machines found")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Add" })).toBeInTheDocument();
  });
});

describe("ErrorBox", () => {
  it("shows the message and retries", () => {
    const onRetry = vi.fn();
    render(<ErrorBox message="Network unreachable" onRetry={onRetry} />);
    expect(screen.getByText("Network unreachable")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(onRetry).toHaveBeenCalled();
  });
});

describe("Toast", () => {
  it("renders an error toast and dismisses", () => {
    const onClose = vi.fn();
    render(<Toast kind="err" message="Import failed" onClose={onClose} />);
    expect(screen.getByText("Import failed")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Dismiss" }));
    expect(onClose).toHaveBeenCalled();
  });
});
