import { useCallback, useEffect, useState } from "react"
import { Anchor, Badge, Group, Paper, Stack, Table, Text } from "@mantine/core"
import { Download } from "lucide-react"
import { HistoryList, RunLink, type Column, type RunLinkView } from "@neon"

import { Section } from "@/components/section"
import { api } from "@/lib/api"
import { formatBytes, formatChannel, formatCount } from "@/lib/format"
import { formatDuration, formatStamp } from "@/lib/time"
import type { RunEntry, RunList } from "@/lib/types"

/** A live run's row keeps up without the whole table being refetched often. */
const POLL_MS = 5000

/**
 * Every recording that has been taken, and what was in it.
 *
 * One row per recording, not per file: recording run 34 twice appends to the
 * same CSV and is two rows, because they are two spans of time with two
 * summaries and pretending otherwise would average them together.
 *
 * The summary — how long, how many rate lines, and what the trigger rate
 * averaged — is what makes this a list of runs rather than a list of files.
 * It is accumulated as the samples arrive, so it is exact and costs nothing;
 * for a recording the service was killed in the middle of, it is recomputed
 * from the CSV, and the row says so.
 */
/**
 * Attach (NEON RunLink): the service whose runs minicom follows, and who follows minicom.
 * Follow DAQ on the All tab is the same thing for the GANIL DAQ in one press.
 */
function Attach({ control, onChanged }: { control: boolean; onChanged: () => void }) {
  const [view, setView] = useState<RunLinkView | null>(null)
  const [peers, setPeers] = useState<string[]>([])
  const [error, setError] = useState<string | null>(null)
  const read = useCallback(() => void api.runLink().then(setView).catch(() => undefined), [])
  useEffect(() => {
    read()
    void api.runPeers().then(setPeers).catch(() => undefined)
    const timer = setInterval(read, POLL_MS)
    return () => clearInterval(timer)
  }, [read])
  const attach = (leader: string) =>
    void api.attach(leader).then(
      (next) => (setView(next), setError(null), onChanged()),
      (err: Error) => setError(err.message),
    )
  return <RunLink view={view} peers={peers} control={control} error={error} onAttach={attach} onDetach={() => attach("")} />
}

/** What fits a row; the rest opens under it (HistoryList). */
const COLUMNS: Column<RunEntry>[] = [
  { key: "run", label: "Run", align: "left", render: (e) => (e.running ? `${e.run} · recording` : e.run) },
  { key: "console", label: "Console", align: "left", render: (e) => e.source_name },
  { key: "started", label: "Started", align: "left", render: (e) => formatStamp(e.started_at) },
  { key: "length", label: "Length", render: (e) => (e.seconds == null ? "—" : formatDuration(e.seconds)) },
  { key: "mean", label: "Mean intr/s", render: (e) => (e.mean == null ? "—" : formatChannel("intr_per_s", e.mean)) },
]

export function RunsPanel({ control, onChanged }: { control: boolean; onChanged: () => void }) {
  const [data, setData] = useState<RunList | null>(null)

  const refresh = useCallback(() => {
    void api
      .listRuns()
      .then(setData)
      .catch(() => undefined)
  }, [])

  useEffect(refresh, [refresh])
  useEffect(() => {
    const timer = setInterval(refresh, POLL_MS)
    return () => clearInterval(timer)
  }, [refresh])

  const runs = data?.runs ?? []

  return (
    <Stack gap="xl">
      <Attach control={control} onChanged={onChanged} />
      <Section
        title="History"
        description={
          data ? (
            <>
              One file per run, in <span className="tabular">{data.csv_dir}</span>, named the way{" "}
              <span className="tabular">cobo_rate_logger.py --run</span> names them. Flushed on
              every rate line, so a service killed mid-run keeps everything up to the last one.
              The next unnumbered run would be <strong>{data.next_run}</strong>.
            </>
          ) : null
        }
      >
        {data && runs.length === 0 ? (
          <Text c="dimmed" size="sm">
            Nothing recorded yet. Start run on the All tab (or a run of the service this one
            follows) records every open console.
          </Text>
        ) : (
          <HistoryList
            columns={COLUMNS}
            rows={runs}
            rowKey={(entry) => entry.id}
            bad={(entry) => entry.interrupted}
            detail={(entry) => (
              <div className="mc-history-detail">
                <span className="tabular">
                  {formatCount(entry.rows)} rate lines · lowest–highest{" "}
                  {entry.min == null || entry.max == null
                    ? "—"
                    : `${formatChannel("intr_per_s", entry.min)} – ${formatChannel("intr_per_s", entry.max)} intr/s`}
                </span>
                {entry.note ? <span>{entry.note}</span> : null}
                {entry.appended ? <span className="faint">added to a file this run already had</span> : null}
                {entry.interrupted ? <span className="faint">the service was stopped mid-run; rebuilt from the file</span> : null}
                <span className="tabular">{entry.filename}</span>
                {entry.rows === 0 ? (
                  <span className="faint">not written yet</span>
                ) : (
                  <Anchor href={api.logDownloadUrl(entry.filename)} download size="sm">
                    <Group gap={4} wrap="nowrap">
                      <Download size={14} /> CSV
                    </Group>
                  </Anchor>
                )}
              </div>
            )}
          />
        )}

        {data ? (
          <Paper withBorder p="md" radius="md">
            <Text size="sm" c="dimmed" mb="xs">
              Columns in every file
            </Text>
            <Group gap={6}>
              {data.columns.map((column) => (
                <Badge key={column} size="sm" variant="default" className="tabular">
                  {column}
                </Badge>
              ))}
            </Group>
          </Paper>
        ) : null}

        <Text size="xs" c="dimmed">
          These hold every rate line at full rate. The CSV button on a chart saves only the
          window on screen, decimated as drawn.
        </Text>
      </Section>

      {data && data.unlisted.length > 0 ? (
        <Section
          title="Other files in the log directory"
          description="CSVs no recording accounts for — copied in by hand, or written by another program. Listed rather than hidden: a file in this folder that the page does not mention is a file somebody will assume was lost."
        >
          <Table.ScrollContainer minWidth={560}>
            <Table>
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>File</Table.Th>
                  <Table.Th>Last written</Table.Th>
                  <Table.Th>Size</Table.Th>
                  <Table.Th />
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {data.unlisted.map((file) => (
                  <Table.Tr key={file.filename}>
                    <Table.Td className="tabular">{file.filename}</Table.Td>
                    <Table.Td className="tabular">{formatStamp(file.modified)}</Table.Td>
                    <Table.Td className="tabular">{formatBytes(file.size)}</Table.Td>
                    <Table.Td>
                      <Anchor href={api.logDownloadUrl(file.filename)} download size="sm">
                        <Group gap={4} wrap="nowrap">
                          <Download size={14} /> CSV
                        </Group>
                      </Anchor>
                    </Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          </Table.ScrollContainer>
        </Section>
      ) : null}
    </Stack>
  )
}
