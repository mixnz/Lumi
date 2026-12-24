import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { Button, Dialog, Field, Help, Menu, Segmented, SettingRow, Switch } from "./index";

describe("Button", () => {
  it("carries its variant and an icon", () => {
    render(
      <Button variant="danger" icon="trash">
        Xóa
      </Button>,
    );
    const button = screen.getByRole("button", { name: "Xóa" });
    expect(button.className).toContain("danger");
    expect(button.querySelector("svg")).toBeTruthy();
    expect(button.getAttribute("type")).toBe("button");
  });
});

describe("Switch", () => {
  it("is a named switch that reports the opposite value", async () => {
    const onChange = vi.fn();
    render(<Switch checked label="Giảm âm lượng" onChange={onChange} />);
    const control = screen.getByRole("switch", { name: "Giảm âm lượng" });
    expect(control.getAttribute("aria-checked")).toBe("true");
    await userEvent.setup().click(control);
    expect(onChange).toHaveBeenCalledWith(false);
  });
});

describe("Segmented", () => {
  it("marks the value and reports a click", async () => {
    const onChange = vi.fn();
    const options = [
      { value: "auto", label: "Tự động" },
      { value: "manual", label: "Khi bấm phím" },
    ];
    render(<Segmented label="Khi nào đọc" value="auto" options={options} onChange={onChange} />);
    expect(screen.getByRole("radio", { name: "Tự động" }).getAttribute("aria-checked")).toBe("true");
    await userEvent.setup().click(screen.getByRole("radio", { name: "Khi bấm phím" }));
    expect(onChange).toHaveBeenCalledWith("manual");
  });
});

describe("Field and SettingRow", () => {
  it("name their control and show an error as an alert", () => {
    render(
      <Field label="Cỡ chữ" error="Sai rồi.">
        <input />
      </Field>,
    );
    expect(screen.getByLabelText("Cỡ chữ")).toBeTruthy();
    expect(screen.getByRole("alert").textContent).toBe("Sai rồi.");
  });

  it("shows the description of a row", () => {
    render(
      <SettingRow label="Phụ đề" description="Trên game">
        <input aria-label="x" />
      </SettingRow>,
    );
    expect(screen.getByText("Trên game")).toBeTruthy();
  });
});

describe("overlays", () => {
  it("Help opens on click and closes on Escape and on an outside click", async () => {
    render(<Help text="Giải thích dài." />);
    const user = userEvent.setup();
    expect(screen.queryByText("Giải thích dài.")).toBeNull();
    await user.click(screen.getByRole("button", { name: "Giải thích" }));
    expect(screen.getByText("Giải thích dài.")).toBeTruthy();
    fireEvent.keyDown(document, { key: "Escape" });
    expect(screen.queryByText("Giải thích dài.")).toBeNull();
    await user.click(screen.getByRole("button", { name: "Giải thích" }));
    await user.click(document.body);
    expect(screen.queryByText("Giải thích dài.")).toBeNull();
  });

  it("Menu closes after an item is chosen and on Escape", async () => {
    const onPick = vi.fn();
    render(
      <Menu label="Profile A">
        <button type="button" onClick={onPick}>
          Thêm profile
        </button>
      </Menu>,
    );
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Profile A" }));
    await user.click(screen.getByRole("button", { name: "Thêm profile" }));
    expect(onPick).toHaveBeenCalled();
    expect(screen.queryByRole("button", { name: "Thêm profile" })).toBeNull();
    await user.click(screen.getByRole("button", { name: "Profile A" }));
    fireEvent.keyDown(document, { key: "Escape" });
    expect(screen.queryByRole("button", { name: "Thêm profile" })).toBeNull();
  });

  it("Dialog has its title and closes on Escape and by its button", async () => {
    const onClose = vi.fn();
    render(
      <Dialog title="Thêm mô hình" onClose={onClose}>
        nội dung
      </Dialog>,
    );
    expect(screen.getByRole("dialog", { name: "Thêm mô hình" })).toBeTruthy();
    fireEvent.keyDown(document, { key: "Escape" });
    await userEvent.setup().click(screen.getByRole("button", { name: "Đóng" }));
    expect(onClose).toHaveBeenCalledTimes(2);
  });
});
