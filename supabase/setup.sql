-- Run once in the Supabase SQL Editor.
-- Private bucket: 5 MB per file, audio and JSON only.
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('recordings', 'recordings', false, 5242880,
        array['audio/webm', 'audio/mp4', 'audio/ogg', 'application/json'])
on conflict (id) do nothing;

-- Visitors may add files with the expected names. There is no rule for
-- reading, changing or deleting, so the page can do none of those.
create policy "recorder can add files"
on storage.objects for insert to anon
with check (
  bucket_id = 'recordings'
  and name ~ '^s[a-z0-9]{10}/(profile\.json|done\.json|c[0-9]{2}_(fusha|dialect)_t[0-9]{1,2}\.(webm|m4a|ogg))$'
);

-- To stop collecting, run:
-- drop policy "recorder can add files" on storage.objects;
