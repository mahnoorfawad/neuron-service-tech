import { Link } from "react-router-dom";
import TopBar from "../components/TopBar";
import { useAuth } from "../auth";
import logoLight from "../logo-light.png";

const steps = [
  { n: "1", title: "Upload your guides", text: "Add your guest guide, house rules and FAQs as PDF, TXT or Markdown." },
  { n: "2", title: "Guests just ask", text: "“What’s the Wi-Fi password?” “Can I check out late?” Answers arrive in seconds, day or night." },
  { n: "3", title: "Close the gaps", text: "Questions your documents don’t cover are logged, so you know exactly what to add next." },
];

const features = [
  { icon: "📄", title: "Grounded in your documents", text: "Answers come only from what you upload, with the source shown. No made-up prices or policies." },
  { icon: "🙋", title: "Honest when unsure", text: "If the answer isn’t in your docs, the assistant says so and points guests to your team." },
  { icon: "🌍", title: "Speaks your guests’ language", text: "Guests can ask in Spanish, French or German and get answers in the same language." },
  { icon: "📈", title: "Knowledge-gap insights", text: "See unanswered questions and 👎 ratings in one place, and improve every week." },
  { icon: "🎛️", title: "Your voice, your rules", text: "Set the assistant’s name, welcome message and extra instructions without touching code." },
  { icon: "🔒", title: "Private by design", text: "Run on Groq’s fast cloud models, or fully offline with a local model so data never leaves your server." },
];

export default function Landing() {
  const { user } = useAuth();
  const cta = user ? "/chat" : "/register";
  return (
    <div className="landing">
      <TopBar />
      <section className="hero">
        <div className="hero-text">
          <span className="eyebrow">AI concierge for hospitality</span>
          <h1>
            Answer every guest question.
            <br />
            <span className="grad">Even at 3 AM.</span>
          </h1>
          <p className="lead">
            Neuron turns your guest guide into a 24/7 support assistant that answers from <em>your</em> documents,
            and tells you what it couldn’t answer.
          </p>
          <div className="hero-cta">
            <Link to={cta} className="btn lg">{user ? "Open chat" : "Try the live demo"}</Link>
            {!user && <Link to="/login" className="btn ghost lg">Sign in</Link>}
          </div>
          <p className="muted small">
            Demo: <strong>Villa Santa Teresa</strong>, a holiday villa in Costa Rica.
          </p>
        </div>
        <div className="hero-demo" aria-hidden="true">
          <div className="demo-card">
            <div className="demo-head">
              <img src={logoLight} alt="" /> Neuron · Villa Santa Teresa
            </div>
            <div className="bubble user">hey, what’s the wifi password?</div>
            <div className="bubble bot">
              The Wi-Fi network is <strong>VillaSantaTeresa</strong> and the password is <strong>PuraVida123</strong>.
              <span className="chip">📄 Villa_Santa_Teresa.pdf</span>
            </div>
            <div className="bubble user">and checkout?</div>
            <div className="bubble bot">
              Check-out is at <strong>11:00 AM</strong>. Please return the keys to the lockbox. 🌴
            </div>
          </div>
        </div>
      </section>

      <section className="section">
        <h2>How it works</h2>
        <div className="steps">
          {steps.map((s) => (
            <div className="step" key={s.n}>
              <div className="step-n">{s.n}</div>
              <h3>{s.title}</h3>
              <p>{s.text}</p>
            </div>
          ))}
        </div>
      </section>

      <section className="section alt">
        <h2>Built for small hospitality teams</h2>
        <p className="section-lead">
          Villas, guesthouses and boutique hotels answer the same questions every day. Neuron handles the repetitive ones,
          so your team can focus on the guests who need a human.
        </p>
        <div className="features">
          {features.map((f) => (
            <div className="feature" key={f.title}>
              <div className="feature-icon">{f.icon}</div>
              <h3>{f.title}</h3>
              <p>{f.text}</p>
            </div>
          ))}
        </div>
      </section>

      <section className="section cta-band">
        <h2>See it answer from a real guest guide</h2>
        <p>Create a free account and ask the Villa Santa Teresa assistant anything.</p>
        <Link to={cta} className="btn lg light">{user ? "Open chat" : "Start chatting"}</Link>
      </section>

      <footer className="footer">
        <span>© {new Date().getFullYear()} Neuron Service Tech</span>
        <a href="/docs" target="_blank" rel="noreferrer">API docs</a>
      </footer>
    </div>
  );
}
