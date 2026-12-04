import { Autocomplete, Box, TextField, Typography } from '@mui/material'
import { useEffect, useState } from 'react'
import { api, type Indication } from '../api'

interface Props {
  value: Indication | null
  onChange: (v: Indication | null) => void
  label?: string
  exclude?: number[]
}

/** MKB-10 autocomplete: search by code ("C34") or name, diacritics optional ("pluca"). */
export default function IndicationPicker({ value, onChange, label = 'Indikacija (MKB-10)', exclude = [] }: Props) {
  const [input, setInput] = useState('')
  const [options, setOptions] = useState<Indication[]>([])

  useEffect(() => {
    let live = true
    const t = setTimeout(() => {
      api.indications(input).then((r) => live && setOptions(r)).catch(() => {})
    }, 200)
    return () => { live = false; clearTimeout(t) }
  }, [input])

  return (
    <Autocomplete
      value={value}
      onChange={(_, v) => onChange(v)}
      inputValue={input}
      onInputChange={(_, v) => setInput(v)}
      options={options.filter((o) => !exclude.includes(o.id))}
      filterOptions={(x) => x}
      getOptionLabel={(o) => `${o.code} ${o.name}`}
      isOptionEqualToValue={(a, b) => a.id === b.id}
      noOptionsText={input ? 'Nema rezultata' : 'Upišite šifru ili naziv'}
      renderOption={(props, o) => (
        <li {...props} key={o.id}>
          <Box>
            <Typography variant="body2"><b>{o.code}</b> {o.name}</Typography>
            {o.therapeutic_area && <Typography variant="caption" color="text.secondary">{o.therapeutic_area.name}</Typography>}
          </Box>
        </li>
      )}
      renderInput={(p) => <TextField {...p} label={label} placeholder="npr. C34 ili pluća" />}
    />
  )
}
