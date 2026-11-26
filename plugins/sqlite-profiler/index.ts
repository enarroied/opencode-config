// plugins/sqlite-profiler/index.ts
import { Plugin } from "@opencode/plugin"
import path from "node:path"

const run = async (cmd: string[]): Promise<string> => {
  const proc = await Bun.$`${cmd}`.nothrow().quiet()
  return proc.stdout.toString().trim()
}

export default Plugin.define({
  id: "sqlite-profiler",
  async setup(ctx) {
    const toolDir = import.meta.dir
    const python = process.env.SQLITE_PROFILER_PYTHON ?? "python3"
    const script = path.join(toolDir, "sqlite_profiler.py")

    await ctx.tool.transform((editor) => {
      editor.add({
        name: "sqlite_profiler",
        description:
          "Inspect SQLite databases: list tables with no arguments, profile a table with NULL counts and sample rows, or run a read-only SELECT. Results are limited.",
        input: {
          type: "object",
          properties: {
            database: { type: "string", description: "Path to the SQLite database" },
            table: { type: "string", description: "Table to profile" },
            query: { type: "string", description: "Read-only SQL SELECT query" },
            limit: { type: "integer", minimum: 1, maximum: 20, default: 5 },
          },
          required: ["database"],
          additionalProperties: false,
        },
        options: { codemode: false },
        execute: async (input) => {
          const args = input as { database: string; table?: string; query?: string; limit?: number }
          const database = path.resolve(ctx.location.directory, args.database)
          const limit = String(Math.min(Math.max(args.limit ?? 5, 1), 20))
          const base = [python, script, database]

          let output: string
          if (args.table) {
            output = await run([...base, "--table", args.table, "--limit", limit])
          } else if (args.query) {
            output = await run([...base, "--query", args.query, "--limit", limit])
          } else {
            output = await run(base)
          }
          return { content: output }
        },
      })
    })
  },
})
