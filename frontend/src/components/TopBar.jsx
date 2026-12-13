import { Link, NavLink, useNavigate } from "react-router-dom";
import { useAuth } from "../auth";
import logo from "../logo.png";

export default function TopBar() {
  const { user, signOut } = useAuth();
  const navigate = useNavigate();
  return (
    <header className="topbar">
      <Link to="/" className="brand">
        <img src={logo} alt="" />
        <span>Neuron Service Tech</span>
      </Link>
      <nav>
        {user && <NavLink to="/chat">Chat</NavLink>}
        {user?.role === "admin" && <NavLink to="/admin">Admin</NavLink>}
        {user ? (
          <>
            <span className="who" title={user.email}>{user.first_name || user.email}</span>
            <button
              className="btn ghost sm"
              onClick={() => {
                signOut();
                navigate("/");
              }}
            >
              Sign out
            </button>
          </>
        ) : (
          <>
            <NavLink to="/login">Sign in</NavLink>
            <Link to="/register" className="btn sm">Get started</Link>
          </>
        )}
      </nav>
    </header>
  );
}
