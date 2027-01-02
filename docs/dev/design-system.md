# Design system

Read this guide before you build or change a page of the public website or the installer. It covers the choice of fonts, colors, and components. It also describes how a page must behave. Apply it to new pages and to the parts of a page that you change.

The code is the source of truth. The components define how they look, and [theme.css](../../web/packages/ui/src/theme.css) holds the fonts and colors. To see a component or its options, open its file from the links below. For the layout of the web workspace, see [web/README.md](../../web/README.md).

## Principles

1. **Let the photo supply the color.** Film simulations are easier to judge on a black and white page. Do not add another color to text or controls.
2. **Show one next step.** A reader with a camera in hand must see at once what to do next. Give everything else less weight.
3. **Separate with space, lines, and type.** Use boxes only for choices and tools. Keep corners square.
4. **Show the camera.** An emulator screenshot or a drawing beside a step explains more than another sentence.
5. **Use the browser's controls.** They already work with a keyboard and a screen reader.
6. **Reuse before you add.** Look in the component lists below first. Add a shared class or component when a second place needs it.

## Type and color

Use the names that theme.css defines. Do not write a color value in a page. Sizes and spacing come from the default Tailwind scale.

| Name | Use it for |
|---|---|
| `display` | The product name, page titles, and section titles. Keep them short, because the letters are wide and heavy. |
| `sans` | All other text. Use bold for labels and for the one line that matters most. |
| `ink` | Text, borders of controls, the main button, and the selected item. |
| `ink-soft` | Explanations under a title or a choice. |
| `muted` | Credits and steps that the reader has not reached. |
| `rule` | Thin lines between items, and borders of choices that are not selected. |
| `track`, `worst` | The bars in the result of a LUT fit. |
| `like` | The heart of a film simulation that the reader likes. |

There is no color for errors or success. Say it in words, as described under [Messages and errors](#messages-and-errors).

Each page has one title of level 1. Headings below it follow in order, without skipping a level.

## Components

### Both apps

- `btn`: every button, and a link that looks like a button. Fill it with black for the main action.
- `section-title`: the title of a large section, under a thick black line.
- [`MenuEditor`](../../web/packages/ui/src/components/MenuEditor.tsx): choose and order the film simulations of the ART menu.
- [`StripPreview`](../../web/packages/ui/src/components/StripPreview.tsx): show a film simulation name as the camera shows it.
- [`FlashSteps`](../../web/packages/ui/src/components/FlashSteps.tsx): show the slides for a firmware update on the camera. To show one of the drawings beside a step, use [`FlashDrawing`](../../web/packages/ui/src/components/FlashDrawing.tsx).
- [`FilmCredit`](../../web/packages/ui/src/components/FilmCredit.tsx): credit the sources on each page that offers film simulations.

### Installer

- [`PageFrame`](../../web/packages/ui/src/components/PageFrame.tsx): the header and footer around every tool.
- [`AppMenu`](../../web/apps/local/src/AppMenu.tsx): move between tools, or open Help.
- [`Timeline`](../../web/apps/local/src/Timeline.tsx): show where the reader is in a flow of several steps.
- [`Step`](../../web/apps/local/src/parts.tsx): one screen of a flow with its title and buttons.
- [`Choice`](../../web/apps/local/src/parts.tsx): pick one of a few options that each need a line of explanation. For a long list of short names, use a select.
- [`primary`](../../web/apps/local/src/parts.tsx) and [`secondary`](../../web/apps/local/src/parts.tsx): the main button of a step, and the buttons beside it.

### Website

- [`Layout`](../../web/apps/site/src/Layout.tsx): the header and footer around every page.
- [`Link`](../../web/apps/site/src/Link.tsx): a link to another page of the website. For any other address, use a normal link.
- [`Chevron`](../../web/packages/ui/src/components/Chevron.tsx): mark a button that leads to another page.
- [`FirmwareSelect`](../../web/packages/ui/src/components/FirmwareSelect.tsx): ask which EPM2Mod version the camera has.
- [`LutCreator`](../../web/packages/ui/src/components/LutCreator.tsx): turn a LUT into a film simulation.
- [`Loading`](../../web/apps/site/src/Loading.tsx) and [`LoadFailed`](../../web/apps/site/src/Loading.tsx): fill the place of a page or tool that is loading or did not load.

## Behavior

### Buttons

- Give each page or step one black button, for the main action. Other buttons have a white background. In a group of buttons, black marks the selected one.
- In a flow, put the main button at the right and **Back** at the left. On a narrow screen, stack the buttons at full width with the main button first.
- On a website page, put the button at the left under its text.
- Use a button for an action and a link for an address.
- If an action cannot start yet, disable its button and say near it what is missing.
- While an action runs, disable its button and say what is happening (**Checking…**). A second press must not start the action again.

### Progress

- For work that takes longer than a moment, name the current stage. Show a progress bar when the steps can be counted. If the work takes many seconds, say about how long.
- While files are written to the card, tell the reader not to remove it. Prevent a move to another tool until the work ends.

### Messages and errors

- Say what happened, then what to do next. If trying again can help, offer **Try again**.
- Put the message beside the control that caused it. If it concerns the whole step, put it above the step.
- Mark a message that needs attention with a black bar at its left, so that it stands out without color.
- Keep what the reader entered or chose.
- Announce errors to screen readers as an alert, and results as a status.

### Leaving and deleting

- In the installer, open links to other pages in a new tab. The reader then keeps their place.
- Before an action deletes something that the reader made, ask with the browser's confirm dialog. Name what is lost. Do not ask before an action that the reader can undo.

### Keyboard and screen readers

- Everything that works with a pointer works with the keyboard, in the order of the page. The focused control has a visible outline.
- When a screen replaces another, move the focus to its title.
- Give each icon button a name, and hide decorative icons from screen readers.
- Describe what a picture shows. If the text beside it already says so, leave the description empty.

### Contrast and size

- Text has a contrast of at least 4.5:1 with its background. Large text needs 3:1. So do outlines and borders that identify a control.
- Do not show a state by color alone. Add a word or a mark.
- A control is at least 24 by 24 CSS pixels. Links inside a sentence can be smaller.

### Narrow screens and motion

- A page works at a width of 320 CSS pixels without scrolling sideways. Columns stack, and a wide table scrolls inside its box.
- Use motion to show that work continues or to explain a step on the camera. If the reader turned on reduced motion in the system settings, stop the motion.

### Words

- Follow [What users read](../../AGENTS.md#what-users-read) in the working rules.
- Use sentence case for titles and buttons. Start a button label with its action (**Add film simulations**).

## Sources

The OM SYSTEM [brand site](https://www.omsystem.com/en/) and [product pages](https://explore.omsystem.com/us/en/om-3) inspired the neutral interface and the large photos. They also inspired the wide headings above plain text and the outlined buttons. Take only such general traits. Do not copy the logo, name, licensed fonts, layouts, text, or pictures.

For buttons and errors, this guide draws on GOV.UK ([buttons](https://design-system.service.gov.uk/components/button/), [error messages](https://design-system.service.gov.uk/components/error-message/)) and Primer ([buttons](https://primer.style/product/components/button/guidelines/), [saving](https://primer.style/product/ui-patterns/saving/)). The numbers for contrast, page width, and control size come from [WCAG 2.2](https://www.w3.org/TR/WCAG22/). Its pages on [status messages](https://www.w3.org/WAI/WCAG22/Understanding/status-messages.html) and [motion](https://www.w3.org/WAI/WCAG22/Understanding/animation-from-interactions.html) explain when to use each screen reader announcement and when to stop an animation.
