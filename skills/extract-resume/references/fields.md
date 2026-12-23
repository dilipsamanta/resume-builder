# How to fill in each field

Every personal and job field has `value`, `source` and `status`.

| Situation | value | source | status |
|---|---|---|---|
| Clearly written in the resume | as written | `resume` | `confirmed` |
| In the resume but unclear | best reading | `resume` | `unconfirmed` |
| Not in the resume, not asked yet | `""` | `resume` | `unconfirmed` |
| The user answered | their answer | `user` | `confirmed` |
| The user says it does not apply | `""` | `user` | `not_applicable` |

Never fill a value from general knowledge, such as a country worked out from a city, or a postal code looked up from an address. Ask, and offer the likely answer as a choice.

## Personal fields

- `prefix`: use it only if it is written. Never infer it from a name or gender.
- `given_names`: required. If it is unclear which part of the name is the family name, ask. Many cultures write the family name first, and some people have only one name.
- `middle_name`, `preferred_name`: only if written or given by the user.
- `local_given_names`, `local_family_name`: the name in the person's own script. If the resume shows one, use it. Otherwise ask once whether these apply.
- `address_line_1` to `address_line_3`, `city`, `state`, `postal_code`, `country`: split an address only where the parts are clear. Many resumes give only a city; ask for the rest together in one question.
- `email_address`: compare the visible text with the link. If they differ, ask which is right.
- `phone_number`: without the country code.
- `country_phone_code`: only if the number is written with one, such as `+1`. Otherwise ask.
- `phone_device_type`: always ask (Mobile, Home or Work), unless the resume labels the number, such as "Mobile:".
- `phone_extension`: only if written. Otherwise ask about it together with the device type.

## Work experience

- Newest first. If one company has several titles, make one entry for each, and repeat the company and location.
- `role_description`: copy it word for word, one line for each paragraph or bullet, joined with `\n`. Do not correct spelling, shorten or merge lines. If a job has none, ask whether to leave it empty (`not_applicable`).
- `location`: if the job does not give one, ask, and allow "not applicable".
- `from`, `to`: `YYYY-MM`. If only a year is written, save `YYYY` as `unconfirmed` and ask for the month. The date then has `source` `user`.
- "Present", "Current" or similar: `currently_working` is `true`, and `to` is `""` with status `confirmed`.
- If a job has no end date and nothing says it is current, ask. Until then, save `currently_working` as `false` and `to` as `""`, both `unconfirmed`.

## Skills

- List each one as written, one entry each, with its category heading (or `""`) in `category`.
- Take them only from the skills section. Skills mentioned only in job descriptions are found later, by `match-skills`.
- For `source` `resume`, leave `evidence` empty. For a skill the user adds, put their answer in `evidence`.
- If there is no skills section, save an empty list and tell the user. `generate-resume` will ask later where to put one.

## Do not save

Salary, visa or work permission, notice period, gender, ethnicity, disability, date of birth, marital status, ID numbers and similar. If the resume contains any of these, leave them out of the profile.
