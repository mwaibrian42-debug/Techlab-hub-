"""Lessons, project ideas, cheat sheets and starter materials for the Techlab Hub learning area.
Edit this file to add lessons. 'expect' is the exact text the program must print; 'has' are patterns the HTML must contain."""

def L(id, title, body, task, starter, expect=None, has=None, hint=""):
    return dict(id=id, title=title, body=body, task=task, starter=starter, expect=expect, has=has or [], hint=hint)

PYTHON = [
 L("python-1", "Hello, world", ["Every program starts by showing something. `print()` shows text on the screen. Text goes inside quotes."],
   "Make the program print exactly: Hello, Techlab!", '# Change the text so the program prints: Hello, Techlab!\nprint("Hello, world")\n', "Hello, Techlab!",
   hint="Only the words inside the quotes need to change."),
 L("python-2", "Variables", ["A variable stores a value under a name, like `price = 250`. You can do maths with variables: `*` multiplies, `+` adds."],
   "Print the total cost of 4 items that cost 250 each, using the variables.", "price = 250\nquantity = 4\n# print the total (price times quantity)\n", "1000",
   hint="print(price * quantity)"),
 L("python-3", "Loops", ["A `for` loop repeats code. `range(1, 6)` gives the numbers 1 to 5. Lines inside the loop are indented."],
   "Print the numbers 1 to 5, each on its own line.", "# use a for loop with range(1, 6)\n", "1\n2\n3\n4\n5",
   hint="for n in range(1, 6): then an indented print(n)"),
 L("python-4", "Decisions", ["`if` lets code choose. Compare values with `>=`, `==` and `<`. `else` runs when the condition is false."],
   "The score is 72. Print Pass if it is 50 or more, otherwise print Fail.", "score = 72\n# write an if / else here\n", "Pass",
   hint="if score >= 50: print(\"Pass\") then else:"),
 L("python-5", "Functions", ["A function is a named block of code you can reuse. `def square(n):` starts one and `return` gives a value back."],
   "Write a function square(n) that returns n times n, then print square(9).", "# define square here\n\nprint(square(9))\n", "81",
   hint="def square(n): return n * n"),
 L("python-6", "Dictionaries", ["A dictionary stores pairs, like `{\"tea\": 50}`. `prices.values()` gives all the values and `sum()` adds numbers."],
   "Print the total price of everything in the basket.", 'prices = {"tea": 50, "bread": 60, "milk": 70}\n# print the total of all prices\n', "180",
   hint="print(sum(prices.values()))"),
]

JAVASCRIPT = [
 L("javascript-1", "Hello, world", ["`console.log()` shows a message in the output. Text goes inside quotes."],
   "Make the program print exactly: Hello, Techlab!", '// Change the text so the program prints: Hello, Techlab!\nconsole.log("Hello, world");\n', "Hello, Techlab!"),
 L("javascript-2", "Variables", ["`const` stores a value that will not change, `let` one that can. Use `*` to multiply."],
   "Print the total cost of 4 items that cost 250 each, using the variables.", "const price = 250;\nconst quantity = 4;\n// print the total\n", "1000",
   hint="console.log(price * quantity);"),
 L("javascript-3", "Loops", ["A `for` loop has three parts: a start, a stop test and a step, like `for (let i = 1; i <= 5; i++)`."],
   "Print the numbers 1 to 5, each on its own line.", "// use a for loop\n", "1\n2\n3\n4\n5",
   hint="for (let i = 1; i <= 5; i++) { console.log(i); }"),
 L("javascript-4", "Decisions", ["`if (condition) { ... } else { ... }` picks one path. Compare with `>=`, `===` and `<`."],
   "The score is 72. Print Pass if it is 50 or more, otherwise print Fail.", "const score = 72;\n// write an if / else here\n", "Pass"),
 L("javascript-5", "Functions", ["`function square(n) { return n * n; }` makes a reusable block. Call it with `square(9)`."],
   "Write a function square(n) that returns n times n, then print square(9).", "// define square here\n\nconsole.log(square(9));\n", "81"),
 L("javascript-6", "Objects", ["An object stores named values: `{ tea: 50 }`. `Object.values(obj)` lists the values and `.reduce()` can add them up."],
   "Print the total price of everything in the basket.", "const prices = { tea: 50, bread: 60, milk: 70 };\n// print the total of all prices\n", "180",
   hint="Object.values(prices).reduce((a, b) => a + b, 0)"),
]

WEB = [
 L("web-1", "Your first page", ["HTML describes a page with tags. `<h1>` is the main heading and `<p>` is a paragraph. Most tags open and close: `<p>Hello</p>`."],
   "Add an h1 heading and a paragraph about yourself, then press Check.", "<!-- Add an h1 heading and a p paragraph -->\n",
   has=[r"<h1[^>]*>\s*\S", r"<p[^>]*>\s*\S"], hint="<h1>My name</h1> then <p>A sentence about me</p>"),
 L("web-2", "Lists", ["`<ul>` makes a bullet list and each item is an `<li>`."],
   "Make a list of 3 things you want to build.", "<h2>I want to build</h2>\n<!-- add a ul with three li items -->\n",
   has=[r"<ul\b", r"(<li\b.*?</li>.*?){3}"]),
 L("web-3", "Links and images", ["`<a href=\"...\">text</a>` makes a link. `<img src=\"...\" alt=\"...\">` shows a picture."],
   "Add a link and an image (any web address will do).", "<!-- add an a tag with href and an img tag with src -->\n",
   has=[r"<a\b[^>]*\bhref\s*=\s*[\"'][^\"']+[\"']", r"<img\b[^>]*\bsrc\s*=\s*[\"'][^\"']+[\"']"]),
 L("web-4", "Colours with CSS", ["CSS styles a page. Put rules inside `<style>` like `h1 { color: red; }`. A rule has a selector and properties."],
   "Make the heading red using a style tag.", "<style>\n  /* style the h1 here */\n</style>\n<h1>Techlab Hub</h1>\n",
   has=[r"<style[\s>]", r"color\s*:\s*\S"]),
 L("web-5", "Layout with flexbox", ["`display: flex` puts children side by side. `gap` adds space between them."],
   "Put the three boxes side by side using flexbox.", '<style>\n  .row { /* make this a flex row */ }\n  .box { background: #ddd; padding: 20px; }\n</style>\n<div class="row">\n  <div class="box">One</div>\n  <div class="box">Two</div>\n  <div class="box">Three</div>\n</div>\n',
   has=[r"display\s*:\s*flex", r"<style[\s>]"]),
]

def I(title, level, blurb, code):
    return dict(title=title, level=level, blurb=blurb, code=code)

LANGS = {
 "python": dict(name="Python", runs="py", blurb="Readable and powerful. Great for automation, AI, data and backends.", lessons=PYTHON,
   ideas=[I("Tip calculator", "Easy", "Work out the tip and the total for a restaurant bill.", "bill = 1800\ntip_percent = 10\n# work out the tip, then print the tip and the total\n"),
          I("Grade book", "Easy", "Store scores for students and print the class average.", 'scores = {"Amina": 78, "Brian": 64, "Cheri": 91}\n# print the average score\n'),
          I("Number guessing helper", "Medium", "Tell the player if each guess is too high, too low or correct.", "secret = 7\nguesses = [3, 9, 7]\n# loop over the guesses and print a message for each\n"),
          I("Shopping basket", "Medium", "Add up items, apply 16% VAT and print a receipt.", 'basket = [{"name": "Tea", "price": 50, "qty": 2}, {"name": "Bread", "price": 60, "qty": 1}]\n# write a function that returns the total with VAT, then print a receipt\n')],
   cheat=['print("text")   # show something', "x = 5   # store a value", 'name = "Amina"   # text', "for i in range(3):   # repeat", "if x > 3:   # decide", "def add(a, b):   # make a function", "items = [1, 2, 3]   # a list", 'd = {"key": "value"}   # a dictionary']),
 "javascript": dict(name="JavaScript", runs="js", blurb="The language of the web. Runs in every browser and on servers too.", lessons=JAVASCRIPT,
   ideas=[I("Temperature converter", "Easy", "Convert Celsius to Fahrenheit for a few values.", "const celsius = [0, 25, 100];\n// print each value converted to Fahrenheit (C * 9 / 5 + 32)\n"),
          I("Palindrome checker", "Easy", "Check if words read the same backwards.", 'const words = ["level", "code", "radar"];\n// print true or false for each word\n'),
          I("Cart total with discount", "Medium", "Add up prices and take 10% off orders above 1000.", "const cart = [350, 500, 400];\n// calculate the total and apply the discount\n"),
          I("Countdown", "Medium", "Print a countdown from 10 to 1, then Lift off!", "// write a loop that counts down\n")],
   cheat=['console.log("text");   // show something', "const x = 5;   // fixed value", "let n = 0;   // changeable value", "for (let i = 0; i < 3; i++) {}   // repeat", "if (x > 3) {} else {}   // decide", "function add(a, b) { return a + b; }", "const list = [1, 2, 3];   // an array", "const o = { key: 'value' };   // an object"]),
 "web": dict(name="HTML & CSS", runs="web", blurb="Build real web pages. See the result live as you type.", lessons=WEB,
   ideas=[I("Personal profile page", "Easy", "A page with your name, photo, short bio and links.", "<h1>Your name</h1>\n<p>Write a short bio here.</p>\n"),
          I("Restaurant menu", "Easy", "A menu with starters, mains and prices in lists.", "<h1>Menu</h1>\n<!-- add headings and lists -->\n"),
          I("Product card", "Medium", "A card with image, title, price and a Buy button, styled with CSS.", "<style>\n  .card { border: 1px solid #ccc; padding: 16px; width: 240px; }\n</style>\n<div class=\"card\">\n  <h3>Product name</h3>\n</div>\n"),
          I("Landing page hero", "Medium", "A big headline, a sentence and a button centred on the page.", "<style>\n  .hero { text-align: center; padding: 60px 20px; }\n</style>\n<div class=\"hero\">\n  <h1>Your headline</h1>\n</div>\n")],
   cheat=["<h1>Heading</h1>   <p>Paragraph</p>", "<a href=\"url\">link</a>", "<img src=\"url\" alt=\"text\">", "<ul><li>item</li></ul>", "<div class=\"box\"> ... </div>", "<style> h1 { color: red; } </style>", ".box { padding: 16px; background: #eee; }", ".row { display: flex; gap: 12px; }"]),
}

TOOLS = [  # (language or "all", title, url, note)
 ("all", "Visual Studio Code", "https://code.visualstudio.com/", "A free code editor to use on your own computer once you outgrow the browser."),
 ("all", "Git and GitHub", "https://git-scm.com/book/en/v2", "Save your work, track changes and share projects. GitHub hosts them at https://github.com/."),
 ("all", "freeCodeCamp", "https://www.freecodecamp.org/", "Free courses and projects with certificates."),
 ("python", "Python tutorial (official)", "https://docs.python.org/3/tutorial/", "The official step-by-step tutorial."),
 ("python", "Python Tutor", "https://pythontutor.com/", "Watch your code run one line at a time."),
 ("javascript", "MDN JavaScript Guide", "https://developer.mozilla.org/en-US/docs/Web/JavaScript/Guide", "Clear reference and guides from Mozilla."),
 ("javascript", "javascript.info", "https://javascript.info/", "A modern JavaScript tutorial with exercises."),
 ("web", "MDN Learn web development", "https://developer.mozilla.org/en-US/docs/Learn_web_development", "Structured HTML, CSS and JavaScript lessons."),
 ("web", "A guide to flexbox", "https://css-tricks.com/snippets/css/a-guide-to-flexbox/", "Every flexbox property with pictures."),
]
