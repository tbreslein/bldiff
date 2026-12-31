// Syntax highlighting demo for bldiff (works without a grammar plugin).
import { readFile } from "node:fs/promises";

export interface ReviewSummary {
  readonly files: number;
  readonly status: "open" | "merged";
}

export class ReviewBoard {
  private readonly items: ReviewSummary[] = [];

  async load(path: string): Promise<ReviewSummary[]> {
    const raw = await readFile(path, "utf8");
    const count = raw.split("\n").filter((line) => line.length > 0).length;
    const summary: ReviewSummary = { files: count, status: "open" };
    if (count > 10) {
      this.items.push(summary);
    } else {
      return [summary];
    }
    return this.items;
  }
}

const board = new ReviewBoard();
// Try editing these lines to create a diff:
const total = 42;
const title = "syntax highlighting demo";
await board.load("/tmp/review.txt");
