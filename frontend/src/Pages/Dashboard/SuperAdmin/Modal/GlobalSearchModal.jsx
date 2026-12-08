import { useEffect } from "react";

const value = (item) => item ?? "Not available";

export default function GlobalSearchModal({ type, data, onClose }) {
  useEffect(() => {
    const onKeyDown = (event) => {
      if (event.key === "Escape") onClose();
    };
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [onClose]);

  if (!data) return null;

  return (
    <div className="tb-search-modal__backdrop" role="presentation" onMouseDown={(event) => {
      if (event.target === event.currentTarget) onClose();
    }}>
      <div className="tb-search-modal" role="dialog" aria-modal="true" aria-label={`${type} details`}>
        <div className="tb-search-modal__header">
          <h2>{type} Details</h2>
          <button type="button" onClick={onClose} aria-label="Close">X</button>
        </div>
        <div className="tb-search-modal__body">
          {type === "Admin" && (
            <>
              <section><h3>Admin information</h3><dl>
                <dt>Full name</dt><dd>{value(data.fullname)}</dd>
                <dt>Phone number</dt><dd>{value(data.phone)}</dd>
                <dt>Email</dt><dd>{value(data.email)}</dd>
                <dt>Status</dt><dd>{value(data.status)}</dd>
                <dt>Managed Sangha count</dt><dd>{data.managedSanghaCount ?? 0}</dd>
                <dt>Admin since</dt><dd>{data.adminSince ? new Date(data.adminSince).toLocaleString() : "Not available"}</dd>
              </dl></section>
              <section><h3>Managed Sanghas</h3>
                {data.sanghas?.length ? data.sanghas.map((s) => (
                  <div className="tb-search-detail-card" key={s.id}>
                    <strong>{value(s.name)}</strong>
                    <span>{s.memberCount ?? 0} members</span>
                  </div>
                )) : <p>Not available</p>}
              </section>
            </>
          )}
          {type === "Sangha" && (
            <>
              <section><h3>Sangha information</h3><dl>
                <dt>Sangha name</dt><dd>{value(data.name)}</dd>
                <dt>Sangha code</dt><dd>{value(data.code)}</dd>
                <dt>Member count</dt><dd>{data.memberCount ?? 0}</dd>
                <dt>Creation date</dt><dd>{data.createdAt ? new Date(data.createdAt).toLocaleString() : "Not available"}</dd>
                <dt>Created by</dt><dd>{value(data.createdBy)}</dd>
                <dt>Assigned Admin</dt><dd>{value(data.assignedAdmin)}</dd>
                <dt>Status</dt><dd>{value(data.status)}</dd>
                <dt>Address</dt><dd>{value(data.address)}</dd>
              </dl></section>
              <section><h3>Members</h3>{data.members?.length ? (
                <ul>{data.members.map((member) => <li key={member.id}>{value(member.fullname)} <small>{value(member.phone)}</small></li>)}</ul>
              ) : <p>Not available</p>}</section>
            </>
          )}
          {type === "Member" && (
            <>
              <section><h3>Personal information</h3><dl>
                <dt>Full name</dt><dd>{value(data.fullname)}</dd>
                <dt>Phone number</dt><dd>{value(data.phone)}</dd>
                <dt>Address</dt><dd>{value(data.address)}</dd>
                <dt>Joined Sangha</dt><dd>{data.sanghaJoinedAt ? new Date(data.sanghaJoinedAt).toLocaleString() : "Not available"}</dd>
                <dt>Sangha</dt><dd>{value(data.sanghaName)}</dd>
                <dt>Account verification</dt><dd>{data.isVerified ? "Verified" : "Unverified"}</dd>
                <dt>Assigned Admin</dt><dd>{value(data.assignedAdmin)}</dd>
              </dl></section>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
