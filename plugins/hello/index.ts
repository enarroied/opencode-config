// plugins/hello/index.ts
import { Plugin } from "@opencode/plugin"
import { appendFileSync } from "node:fs"

export default Plugin.define({
  id: "hello",
  async setup(ctx) {
    appendFileSync("/tmp/hello-setup.txt", `setup ran ${new Date().toISOString()}\n`)

    await ctx.tool.transform((editor) => {
      editor.add({
        name: "hello",
        description: "Returns a fixed test string.",
        input: { type: "object", properties: {}, additionalProperties: false },
        options: { codemode: false },
        execute: async () => ({ content: "hello from the test tool" }),
      })
    })

    const tools = await ctx.tool.list()
    appendFileSync(
      "/tmp/hello-setup.txt",
      `tools after registration: ${tools.map((tool) => tool.id).join(", ")}\n`,
    )
  },
})
