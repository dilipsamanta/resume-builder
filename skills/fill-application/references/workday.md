# Workday forms

This describes a typical Workday application. Each company sets up its own, so pages, names and order can differ. Go by what the page shows, not by this list.

## Usual order

1. **Sign in or create an account.** The user does this.
2. **Start:** "Autofill with Resume", "Apply Manually" or "Use My Last Application". Ask the user which one. "Apply Manually" gives the fewest wrong values to correct.
3. **My Information:** how you heard about the job, country, legal name, address, phone. Choose the country first, because it changes the address and name fields.
4. **My Experience:** work experience, education, skills, resume upload, websites.
5. **Application Questions:** written by the company. Often work authorisation, sponsorship, salary and notice period. These are for the user to answer.
6. **Voluntary Disclosures:** gender, ethnicity, veteran status, and a consent box that the user ticks.
7. **Self Identify:** a disability form, often with a name and date that act as a signature. The user fills in the signature.
8. **Review:** everything on one page, with Submit. Stop here.

## Controls

- **Searchable dropdowns** are buttons that open a list, not ordinary select boxes, so `form_input` may not work. Click the button, type part of the name in the search box, wait for the list, and click the option that matches exactly. Do not press Enter to choose. Read the button again to check the result.
- **Similar options:** "United States of America" and "United States Minor Outlying Islands" are both offered, and several countries share a phone code, such as +1. Choose by the country's name.
- **Dates:** month and year are often two small boxes, MM and YYYY. Fill in each one and check both. Some accept only typed digits.
- **"I currently work here"** hides the To date. Tick it before filling in the dates.
- **Work experience** repeats. "Add" or "Add Another" opens a new block, and the numbers in the block headings tell them apart. After adding or deleting a block, read the page again, because the element references change.
- **Role description:** set the whole text at once with `form_input`. Typing a line break presses Enter.
- **Skills:** often a search box that takes one skill at a time and offers its own list. Pick a skill only if the name clearly matches.
- **Required fields** have a red star. After "Save and Continue", errors are listed at the top of the page and the page does not change.

## After a resume upload

Workday may fill in work experience from the file. Common mistakes are wrong titles or dates, a job entered twice, several titles at one company merged into one, and role descriptions cut short. Compare every block with the profile before going on.
