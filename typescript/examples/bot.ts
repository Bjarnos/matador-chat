import { Bot } from "../src/index.ts";

const token = process.env.BOT_TOKEN;
if (!token) throw new Error("Set BOT_TOKEN");
const bot = new Bot(token);

bot.on("READY", ({ me }) => console.log(`Connected as @${me.username}`));

bot.on("MESSAGE_CREATE", async (message) => {
  if (message.content === "ping") await message.reply("pong");
});

const question = { name: "question", about: "What to ask", required: true };

bot.command("poll", { about: "Ask the channel a question", options: [question] }, async (ctx) => {
  await ctx.reply({
    cards: [{ title: String(ctx.options.question) }],
    buttons: [
      { id: "vote:yes", label: "Yes", main: true },
      { id: "vote:no", label: "No" },
    ],
  });
});

// Handles both "vote:yes" and "vote:no"; ctx.argument is the part after the colon.
bot.button("vote", (ctx) => ctx.reply(`You voted ${ctx.argument}`, { private: true }));

await bot.start();
