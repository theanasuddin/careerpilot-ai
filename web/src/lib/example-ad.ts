/** An ad for visitors of the demo who have none at hand. The employer is one of those that we made up
 * for it. */
export function exampleAd(today: Date): string {
  const last = new Date(today);
  last.setDate(last.getDate() + 20);
  const closes = last.toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });
  return `Cloud Engineer
Suopursu Systems
Oulu, Finland (hybrid)

Suopursu Systems has two thousand sensors in peat bogs. They tell researchers in nine countries how the bogs are doing, and every ten minutes each of them sends a reading. You'd make sure that they all arrive, also when a storm takes out half of the masts.

What you'll do
- Run our services on AWS, with Docker and Terraform
- Build the pipeline that takes in the readings, in Python and PostgreSQL
- Find out what broke before a researcher writes to us

What we're looking for
- Two or three years of backend or cloud work
- Python, Linux and SQL
- You've run something on AWS that other people depended on
- Good English. Finnish isn't needed.

Nice to have
- Terraform or another way to write infrastructure down
- Kafka, or another message queue

What we offer
- 4,200 to 5,000 euros a month
- Two office days a week in Oulu, and the rest wherever you work best

Apply by ${closes}. Questions? Helmi Ruohonen, who leads the team, answers them: helmi@suopursu.example.`;
}
