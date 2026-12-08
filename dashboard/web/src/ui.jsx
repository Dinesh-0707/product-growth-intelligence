export const Card = ({ title, note, className = "", children }) => (
  <section className={`card ${className}`}>
    {title && <h2>{title}</h2>}
    {note && <p className="note">{note}</p>}
    {children}
  </section>
);

export const Select = ({ name, value, onChange, options }) => (
  <select aria-label={name} value={value} onChange={(e) => onChange(e.target.value)}>
    {options.map(([v, text]) => (
      <option key={v} value={v}>
        {text}
      </option>
    ))}
  </select>
);

export const Table = ({ columns, rows, onRow, selected }) => (
  <div className="table-wrap">
    <table>
      <thead>
        <tr>
          {columns.map((c) => (
            <th key={c.title} className={c.num ? "num" : ""}>
              {c.title}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map((row, i) => (
          <tr
            key={i}
            className={`${onRow ? "clickable" : ""} ${selected === row ? "selected" : ""}`}
            onClick={onRow && (() => onRow(row))}
          >
            {columns.map((c) => (
              <td key={c.title} className={c.num ? "num" : ""}>
                {c.cell(row)}
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  </div>
);
