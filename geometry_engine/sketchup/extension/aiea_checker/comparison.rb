# Compares what SketchUp measured with the record in data/components.json.
# Plain Ruby: nothing here needs SketchUp, so it can be tested without it.
module AIExteriorArchitect
  module Checker
    module Comparison
      SIZE_TOLERANCE = 0.002    # metres, the same as the application's own export check
      VOLUME_TOLERANCE = 0.005  # share of the recorded volume
      VOLUME_FLOOR = 0.0001     # cubic metres; below this, rounding outweighs the share

      # record: the parsed components.json
      # found:  [{ id:, type:, solid:, volume: }], volume in cubic metres
      # bounds: [[x, y, z], [x, y, z]] of the whole model in metres, or nil to leave it out
      # Returns { 'passed' =>, 'components' =>, 'problems' => [text, ...] }
      def self.run(record, found, bounds)
        wanted = {}
        record.fetch('components').each { |c| wanted[c.fetch('component_id')] = c }
        problems = []
        seen = {}
        found.each do |part|
          id = part[:id]
          if id.nil? || id.empty?
            problems << 'A group has no component ID.'
          elsif seen[id]
            problems << "#{id} is in the model twice."
          elsif !wanted[id]
            problems << "#{id} is not in the component list."
          end
          seen[id] = part
        end
        (wanted.keys - seen.keys).each { |id| problems << "#{id} is missing from the model." }
        (wanted.keys & seen.keys).each { |id| problems.concat(part_problems(id, wanted[id], seen[id])) }
        problems.concat(bounds_problems(record, bounds)) if bounds
        { 'passed' => problems.empty?, 'components' => found.length, 'problems' => problems }
      end

      def self.part_problems(id, wanted, part)
        out = []
        if part[:type] != wanted['component_type']
          out << "#{id} is marked #{part[:type]}, not #{wanted['component_type']}."
        end
        return out << "#{id} is not a closed solid in SketchUp." unless part[:solid]

        gap = (part[:volume] - wanted['volume']).abs
        if gap > [wanted['volume'].abs * VOLUME_TOLERANCE, VOLUME_FLOOR].max
          out << format('%s has a volume of %.4f m3, not %.4f m3.', id, part[:volume], wanted['volume'])
        end
        out
      end

      def self.bounds_problems(record, bounds)
        wanted = [record.fetch('bounds_min'), record.fetch('bounds_max')]
        gap = wanted.flatten.zip(bounds.flatten).map { |a, b| (a - b).abs }.max
        return [] if gap <= SIZE_TOLERANCE

        [format('The whole model is %.4f m larger, smaller or further away than recorded.', gap)]
      end
    end
  end
end
